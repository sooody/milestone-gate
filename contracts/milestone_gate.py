# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
MilestoneGate — grant milestones accepted by validator consensus.

A funder (DAO, grant program, company) escrows GEN for one named milestone
of a builder (open-source maintainer, grantee, contractor). The milestone
specification is written in plain language and stored on-chain, immutable.
The builder submits a public evidence URL (repository, release page,
documentation, demo) when they believe the milestone is delivered. Anyone
may then trigger verification: GenLayer validators fetch the evidence page,
judge it against the specification, and reach consensus on a binary verdict.

  ACCEPTED -> the escrow is paid to the builder in the same transaction.
  REJECTED -> the milestone reopens; the builder may fix the deliverable
              and resubmit (up to MAX_ATTEMPTS verifications). If the
              deadline passes without acceptance, the funder reclaims.

Why this needs GenLayer: milestone acceptance is a judgment over live web
evidence (does this release actually implement what the spec promised?) in
natural language. A deterministic EVM contract cannot read a repository or
interpret a spec; a single off-chain reviewer is exactly the trusted,
slow, capturable committee that grant programs struggle with today — and
builders cannot prove a committee wrong. MilestoneGate puts the acceptance
judgment itself under validator consensus: the funder cannot move the
goalposts after funding, and the builder cannot get paid for vaporware.
"""

from dataclasses import dataclass

from genlayer import *

MAX_ATTEMPTS = 3


@allow_storage
@dataclass
class Milestone:
    id: u256
    funder: Address
    builder: Address
    title: str
    spec: str
    amount: u256
    created_at: str
    deadline: str
    status: str  # "funded" | "submitted" | "accepted" | "reclaimed"
    evidence_url: str
    attempts: u256
    last_verdict: str  # "" | "ACCEPTED" | "REJECTED"
    last_verified_at: str


@gl.evm.contract_interface
class _Recipient:
    class View:
        pass

    class Write:
        pass


class MilestoneGate(gl.Contract):
    milestones: TreeMap[u256, Milestone]
    next_id: u256
    total_escrowed: u256
    total_paid_out: u256
    total_reclaimed: u256

    def __init__(self):
        self.next_id = u256(1)
        self.total_escrowed = u256(0)
        self.total_paid_out = u256(0)
        self.total_reclaimed = u256(0)

    # ------------------------------------------------------------------
    # Funder: create + escrow a milestone in one payable call.
    # deadline is an ISO-8601 UTC string, e.g. "2027-03-31T00:00:00Z".
    # The spec is immutable once funded — that is the point.
    # ------------------------------------------------------------------
    @gl.public.write.payable
    def create_milestone(
        self,
        builder: str,
        title: str,
        spec: str,
        deadline: str,
    ) -> u256:
        amount = gl.message.value
        if amount == u256(0):
            raise Exception("milestone must escrow a positive GEN amount")
        if not title.strip():
            raise Exception("title is required")
        if len(spec.strip()) < 40:
            raise Exception(
                "spec must describe the deliverable and its acceptance "
                "criteria in plain language (40+ chars)"
            )
        if len(deadline.strip()) < 10:
            raise Exception("deadline must be an ISO-8601 date/time")

        milestone_id = self.next_id
        self.next_id = u256(int(self.next_id) + 1)
        self.milestones[milestone_id] = Milestone(
            id=milestone_id,
            funder=gl.message.sender_address,
            builder=Address(builder),
            title=title,
            spec=spec,
            amount=amount,
            created_at=str(gl.message_raw["datetime"]),
            deadline=deadline,
            status="funded",
            evidence_url="",
            attempts=u256(0),
            last_verdict="",
            last_verified_at="",
        )
        self.total_escrowed = u256(int(self.total_escrowed) + int(amount))
        return milestone_id

    # ------------------------------------------------------------------
    # Builder: submit (or resubmit after a rejection) the evidence URL.
    # ------------------------------------------------------------------
    @gl.public.write
    def submit_evidence(self, milestone_id: u256, evidence_url: str) -> None:
        if milestone_id not in self.milestones:
            raise Exception("milestone not found")
        m = self.milestones[milestone_id]
        if m.status not in ("funded", "submitted"):
            raise Exception("milestone is closed")
        if gl.message.sender_address != m.builder:
            raise Exception("only the builder can submit evidence")
        if int(m.attempts) >= MAX_ATTEMPTS:
            raise Exception("verification attempt limit reached")
        if not (evidence_url.startswith("https://") or evidence_url.startswith("http://")):
            raise Exception("evidence_url must be an http(s) URL")
        now = str(gl.message_raw["datetime"])
        if now >= m.deadline:
            raise Exception("deadline has passed")

        m.evidence_url = evidence_url
        m.status = "submitted"
        self.milestones[milestone_id] = m

    # ------------------------------------------------------------------
    # Anyone: ask validators to fetch the evidence and judge the spec.
    # The nondeterministic block returns ONLY "ACCEPTED" or "REJECTED"
    # so strict-equality consensus is realistic across validators.
    # ------------------------------------------------------------------
    @gl.public.write
    def verify_milestone(self, milestone_id: u256) -> str:
        if milestone_id not in self.milestones:
            raise Exception("milestone not found")
        m = self.milestones[milestone_id]
        if m.status != "submitted":
            raise Exception("no evidence awaiting verification")
        if int(m.attempts) >= MAX_ATTEMPTS:
            raise Exception("verification attempt limit reached")

        title = m.title
        spec = m.spec
        evidence_url = m.evidence_url

        def judge() -> str:
            page = gl.nondet.web.render(evidence_url, mode="text")
            task = f"""You are an impartial grant-milestone reviewer.

Milestone: {title}
Acceptance specification agreed by funder and builder:
{spec}

Content of the builder's submitted evidence page ({evidence_url}):
---
{page[:12000]}
---

Decide whether the evidence page demonstrates that the milestone
specification has been delivered. Every concrete requirement in the
specification must be visibly satisfied by the evidence itself; promises,
roadmaps, or claims without supporting detail on the page do not count.
If the page is unrelated to the milestone, is a placeholder, or leaves a
requirement undemonstrated, it does not pass.

Respond with exactly one word: ACCEPTED or REJECTED. No other text."""
            answer = gl.nondet.exec_prompt(task)
            return "ACCEPTED" if "ACCEPTED" in str(answer).upper() else "REJECTED"

        verdict = gl.eq_principle.strict_eq(judge)

        m.attempts = u256(int(m.attempts) + 1)
        m.last_verdict = verdict
        m.last_verified_at = str(gl.message_raw["datetime"])

        if verdict == "ACCEPTED":
            m.status = "accepted"
            amount = int(m.amount)
            self.total_escrowed = u256(int(self.total_escrowed) - amount)
            self.total_paid_out = u256(int(self.total_paid_out) + amount)
            self.milestones[milestone_id] = m
            _Recipient(m.builder).emit_transfer(value=u256(amount))
        else:
            # Reopen for resubmission unless attempts are exhausted; the
            # escrow then stays locked until the funder reclaims after
            # the deadline.
            m.status = "funded"
            self.milestones[milestone_id] = m

        return verdict

    # ------------------------------------------------------------------
    # Funder: reclaim the escrow after the deadline if the milestone was
    # never accepted. ISO-8601 UTC strings compare lexicographically.
    # ------------------------------------------------------------------
    @gl.public.write
    def reclaim_milestone(self, milestone_id: u256) -> None:
        if milestone_id not in self.milestones:
            raise Exception("milestone not found")
        m = self.milestones[milestone_id]
        if m.status not in ("funded", "submitted"):
            raise Exception("milestone is closed")
        if gl.message.sender_address != m.funder:
            raise Exception("only the funder can reclaim")
        now = str(gl.message_raw["datetime"])
        if now < m.deadline:
            raise Exception("deadline has not passed yet")

        m.status = "reclaimed"
        amount = int(m.amount)
        self.total_escrowed = u256(int(self.total_escrowed) - amount)
        self.total_reclaimed = u256(int(self.total_reclaimed) + amount)
        self.milestones[milestone_id] = m
        _Recipient(m.funder).emit_transfer(value=u256(amount))

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------
    @gl.public.view
    def get_milestone(self, milestone_id: u256) -> dict:
        if milestone_id not in self.milestones:
            raise Exception("milestone not found")
        m = self.milestones[milestone_id]
        return {
            "id": int(m.id),
            "funder": m.funder.as_hex,
            "builder": m.builder.as_hex,
            "title": m.title,
            "spec": m.spec,
            "amount_wei": str(int(m.amount)),
            "created_at": m.created_at,
            "deadline": m.deadline,
            "status": m.status,
            "evidence_url": m.evidence_url,
            "attempts": int(m.attempts),
            "max_attempts": MAX_ATTEMPTS,
            "last_verdict": m.last_verdict,
            "last_verified_at": m.last_verified_at,
        }

    @gl.public.view
    def list_milestones(self) -> list:
        return [self.get_milestone(mid) for mid in self.milestones.keys()]

    @gl.public.view
    def stats(self) -> dict:
        return {
            "milestones_created": int(self.next_id) - 1,
            "total_escrowed_wei": str(int(self.total_escrowed)),
            "total_paid_out_wei": str(int(self.total_paid_out)),
            "total_reclaimed_wei": str(int(self.total_reclaimed)),
        }
