# MilestoneGate

Grant milestone escrow where the acceptance call is made by GenLayer
validators instead of a review committee.

I built this after watching how milestone grants usually go: the builder
ships something, then waits. A committee reads (or skims) the deliverable
weeks later, asks for changes that were never in the original spec, or
just goes quiet. Funders have the opposite complaint — they pay for
vaporware because saying no is socially expensive. Both sides are really
arguing about the same thing: who gets to decide whether the work counts.

Here, nobody does. The funder writes the acceptance spec in plain
language when they lock the GEN, and that text can't be edited afterwards.
The builder submits a public evidence URL — repo, release page, docs, a
demo. Then anyone can trigger verification. Validators fetch the page,
compare it against the spec, and vote ACCEPTED or REJECTED.

- ACCEPTED: escrow goes to the builder in the same transaction.
- REJECTED: milestone reopens, builder fixes things and resubmits. Three
  attempts max, otherwise you could just spam verification until a
  lenient validator set waves weak evidence through.
- Deadline passes with no acceptance: funder takes the money back.

## Why this has to be GenLayer

"Does this release actually do what the spec said" is not a question a
normal contract can answer. It has to read a web page and interpret
natural language. The usual workaround is a trusted reviewer with the
escrow keys, which is the committee problem all over again, just with
fewer people. Putting the judgment under validator consensus is the whole
point; without it this is a multisig with extra steps.

## How a milestone flows

1. `create_milestone(builder, title, spec, deadline)` — payable, funder
   locks GEN. Spec needs at least 40 characters; "build the thing" is not
   a spec and validators can't judge it.
2. `submit_evidence(id, url)` — builder only.
3. `verify_milestone(id)` — anyone. Inside the nondet block validators
   render the evidence page and an LLM compares it to the spec. The
   prompt insists every concrete requirement be visible on the page
   itself; roadmaps and promises don't count. Only the one word
   ACCEPTED/REJECTED comes back, because free-text reviews would never
   reach strict-equality consensus.
4. `reclaim_milestone(id)` — funder only, after the deadline.

Views: `get_milestone`, `list_milestones`, `stats`.

## What's in here

```
contracts/milestone_gate.py   the Intelligent Contract
frontend/index.html           static dApp, no build step
scripts/deploy_and_demo.py    deploy + the demo run below, resumable
docs/SUBMISSION.md            notes for the Portal submission
deployment.json               contract address and every demo tx
```

## Deployed demo (Studio testnet)

Contract: `0x0989Cf49a3bb3D78Ad22aBEcdB7E35E51CC3f1Bb`
([explorer](https://explorer-studio.genlayer.com/address/0x0989Cf49a3bb3D78Ad22aBEcdB7E35E51CC3f1Bb))
Deploy tx: `0xacd1215fd6b3581ffc481f47ed0a57a67bbe06ec6f8d9b5aeaf5ac9465e9c5ea`

For evidence I used the public README of my earlier UptimeBond project —
an actual shipped deliverable instead of a page I made up for the demo.
Two milestones, 0.01 GEN each, my wallet playing both funder and builder:

1. Spec asked for docs describing SLA bonds settled by validator
   consensus, automatic payout on BREACH, and the deployed contract
   address. Submitted the README → ACCEPTED, paid out.
   Verify tx `0x0b908b7cf78817bf36a4a68394d9c0b711a0590d2d8a264d5d97f922183df095`
2. Spec asked for repo layout, local frontend instructions, demo flow.
   First submitted example.com on purpose → REJECTED, milestone reopened.
   Resubmitted the real README → ACCEPTED on attempt 2.
   Reject tx `0x4438ccb6da8aaaae8eba9d4609e756a5437162664a1dd7298f5ecbb705a68473`,
   accept tx `0x9d9c4fc3796cbd6a46903bb9405de90cdf7bddb793da532220bc2f282c98f358`

Final stats on-chain: 2 milestones, 0 escrowed, 0.02 GEN paid out.
Full tx list in `deployment.json`.

## Running it

```bash
cd frontend && python3 -m http.server 8000   # then open localhost:8000
~/.genlayer-portal/venv/bin/python scripts/deploy_and_demo.py
```

The script saves progress to `deployment.json` after every transaction,
so if a wait times out you just run it again and it picks up where it
stopped instead of redeploying. That mattered: my first deploy attempt
died with `NonceTooLow (expected=28, actual=27)` and I had to wait and
retry. Also note the deploy locks roughly 0.1 GEN as a fee deposit —
most of it comes back, the whole 9-transaction demo cost about
0.011 GEN in the end, but don't panic at the balance dip mid-run.

## Choices and rough edges

- Evidence has to be a public page. Private repos can't be judged, which
  I think is fine for grant work — publicly funded, publicly verifiable.
- The evidence page gets truncated to 12k characters before judging. A
  huge README with the important part at the bottom could fail unfairly;
  builders should link the specific page, not the repo root, when in doubt.
- Deadlines are ISO strings compared lexicographically. Works because
  everything is UTC `Z`, but it's a hack I'd replace if the SDK grows a
  proper datetime type.
- One milestone per escrow for now. Real grants have five milestones and
  creating them one by one is tedious — batching is the obvious next step,
  along with multi-URL evidence (repo + demo together) and some kind of
  bonded appeal for borderline rejections.

If this ever runs on mainnet, a small cut of accepted payouts would pay
for a keeper that triggers verifications and for hosting the frontend.
Still cheaper than a standing review committee, which is the bar.
