"""Deploy MilestoneGate to GenLayer Studio testnet and run the full demo.

Flow (both verdicts + the resubmission loop):
  Milestone 1: fund -> submit real evidence -> verify = ACCEPTED, builder paid
  Milestone 2: fund -> submit wrong evidence -> verify = REJECTED (reopens)
               -> resubmit real evidence -> verify = ACCEPTED, builder paid

Evidence is the public README of the previously shipped UptimeBond project
(a real deliverable page), so validators judge genuine documentation.
Demo uses the agent wallet as both funder and builder (testnet only).

Reads the agent wallet key from ~/.genlayer-portal/agent-wallet.key inside
this process only; the key is never printed. Progress is saved to
deployment.json after every transaction, so re-running resumes safely.
Usage: ~/.genlayer-portal/venv/bin/python scripts/deploy_and_demo.py
"""
import json
import os
import time

from genlayer_py import create_account, create_client, studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(ROOT, "deployment.json")
WALLET = "0x930874049b35bab688ae2d297dfdb399d7698f27"
EVIDENCE = "https://raw.githubusercontent.com/sooody/uptime-bond/main/README.md"
WRONG_EVIDENCE = "https://example.com/"
AMOUNT = 10**16  # 0.01 GEN testnet


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return {"network": "GenLayer Studio (studionet)", "steps": {}}


def save_state(state):
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def fees_for(client, address, fn, account, args, value=0):
    est = client.estimate_transaction_fees_for_write(
        address=address, function_name=fn, account=account, args=args, value=value
    )
    fees = {"distribution": est["distribution"],
            "feeValue": est.get("feeValue", est.get("fee_value"))}
    alloc = est.get("messageAllocations") or est.get("message_allocations")
    if alloc:
        fees["messageAllocations"] = alloc
    return fees


def wait_decided(client, tx_hash, label):
    print(f"{label}: tx {tx_hash}, waiting for decision...", flush=True)
    for _ in range(40):
        try:
            tx = client.wait_for_transaction_receipt(
                tx_hash, wait_until="decided", interval=5000, retries=12)
            outcome = tx.get("lifecycle", {}).get("outcome") if isinstance(tx, dict) else "?"
            print(f"{label}: decided outcome={outcome}", flush=True)
            return tx
        except Exception as e:
            print(f"{label}: still pending ({type(e).__name__})", flush=True)
            time.sleep(5)
    raise TimeoutError(label)


def main():
    with open(os.path.expanduser("~/.genlayer-portal/agent-wallet.key")) as f:
        account = create_account(f.read().strip())
    assert account.address.lower() == WALLET.lower(), account.address
    client = create_client(chain=studionet, account=account)
    print("balance (wei):", client.get_balance(account.address), flush=True)

    state = load_state()
    steps = state.setdefault("steps", {})

    # deploy first time only; reruns reuse the saved address
    if "contract" not in state:
        with open(os.path.join(ROOT, "contracts/milestone_gate.py")) as f:
            code = f.read()
        est = client.estimate_transaction_fees()
        fees = {"distribution": est["distribution"],
                "feeValue": est.get("feeValue", est.get("fee_value"))}
        deploy_tx = client.deploy_contract(code=code, account=account, args=[], fees=fees)
        state["deploy_tx"] = str(deploy_tx)
        save_state(state)
        tx = wait_decided(client, deploy_tx, "deploy")
        address = None
        if isinstance(tx, dict):
            address = (tx.get("contract_address") or tx.get("recipient")
                       or tx.get("to_address") or tx.get("to"))
        if not address:
            for attr in ("contract_address", "recipient", "to_address", "to"):
                address = getattr(tx, attr, None) or address
        print("deploy result:", tx, flush=True)
        print("contract address candidate:", address, flush=True)
        if not address:
            raise RuntimeError("could not determine contract address from receipt")
        state["contract"] = str(address)
        state["explorer"] = f"https://explorer-studio.genlayer.com/address/{address}"
        save_state(state)

    contract = state["contract"]
    print("contract:", contract, flush=True)

    def call(step, fn, args, value=0):
        if step in steps:
            print(f"{step}: already done ({steps[step]})", flush=True)
            return steps[step]
        tx_hash = client.write_contract(
            address=contract, function_name=fn, account=account, args=args,
            value=value, fees=fees_for(client, contract, fn, account, args, value),
        )
        steps[step] = str(tx_hash)
        save_state(state)
        wait_decided(client, tx_hash, step)
        return steps[step]

    def show(mid, label):
        m = client.read_contract(address=contract, function_name="get_milestone", args=[mid])
        print(f"{label}: {json.dumps(m, default=str)}", flush=True)
        return m

    spec1 = (
        "The evidence page must be project documentation for UptimeBond that "
        "(1) describes SLA bonds settled by validator consensus on GenLayer, "
        "(2) states that on BREACH the bond is paid to the customer "
        "automatically, and (3) lists the deployed GenLayer Studio contract "
        "address 0xbbCE8093B0366099FB983BF7E1Fa52dc18A35290."
    )
    spec2 = (
        "The evidence page must document a shipped UptimeBond dApp: "
        "(1) a repository layout listing the contract, frontend and scripts, "
        "(2) instructions to run the frontend locally with "
        "'python3 -m http.server', and (3) a demo flow / deployment.json "
        "with verification transactions."
    )

    # milestone 1 should sail through
    call("create_milestone_1", "create_milestone",
         [WALLET, "Ship UptimeBond Intelligent Contract + docs", spec1,
          "2027-03-31T00:00:00Z"], value=AMOUNT)
    call("submit_evidence_1", "submit_evidence", [1, EVIDENCE])
    call("verify_milestone_1", "verify_milestone", [1])
    m1 = show(1, "milestone1 after verify")

    # milestone 2: wrong evidence first (expect REJECTED), then fix it
    call("create_milestone_2", "create_milestone",
         [WALLET, "Ship UptimeBond frontend + demo flow", spec2,
          "2027-03-31T00:00:00Z"], value=AMOUNT)
    call("submit_evidence_2_wrong", "submit_evidence", [2, WRONG_EVIDENCE])
    call("verify_milestone_2_rejected", "verify_milestone", [2])
    m2a = show(2, "milestone2 after first verify")
    call("submit_evidence_2_fixed", "submit_evidence", [2, EVIDENCE])
    call("verify_milestone_2_accepted", "verify_milestone", [2])
    m2 = show(2, "milestone2 after resubmission verify")

    stats = client.read_contract(address=contract, function_name="stats", args=[])
    print("stats:", stats, flush=True)
    print("balance (wei):", client.get_balance(account.address), flush=True)

    state["demo_results"] = {
        "milestone_1_status": m1.get("status") if isinstance(m1, dict) else str(m1),
        "milestone_1_verdict": m1.get("last_verdict") if isinstance(m1, dict) else "?",
        "milestone_2_first_verdict": m2a.get("last_verdict") if isinstance(m2a, dict) else "?",
        "milestone_2_status": m2.get("status") if isinstance(m2, dict) else str(m2),
        "milestone_2_verdict": m2.get("last_verdict") if isinstance(m2, dict) else "?",
        "milestone_2_attempts": m2.get("attempts") if isinstance(m2, dict) else "?",
        "stats": stats if isinstance(stats, dict) else str(stats),
        "evidence_url": EVIDENCE,
        "note": "Demo wallet acts as both funder and builder; testnet GEN only.",
    }
    save_state(state)
    print(json.dumps(state, indent=2, default=str), flush=True)


if __name__ == "__main__":
    main()
