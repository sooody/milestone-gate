# Portal submission notes — MilestoneGate

## What it is

MilestoneGate escrows grant money against a plain-language spec and lets
GenLayer validators decide whether the delivered work meets it. Funder
locks GEN and writes the acceptance criteria (immutable after that).
Builder submits a public evidence URL when the work is done. Anyone
triggers verification; validators fetch the page, judge it against the
spec, ACCEPTED pays the builder on the spot, REJECTED reopens the
milestone for another try (3 attempts max). Past the deadline with no
acceptance, the funder reclaims.

## The problem

Milestone grants run on review committees, and committees are where
grants go to wait. Builders ship and then sit in limbo while reviewers
reinterpret the spec; funders pay for vaporware because rejecting someone
they know is awkward. I wanted the spec fixed at funding time and the
verdict out of both parties' hands.

## Using it

Connect a wallet in the frontend, fund a milestone (builder, title, spec,
amount, deadline). Builder pastes the evidence URL on the milestone card.
Anyone hits "Trigger validator verification" and watches the tx go
submitted → decided → finalized, with explorer links. The list reads
status, verdict and attempt count straight from the contract.

## Links

- Repo: https://github.com/sooody/milestone-gate
- Demo page: https://raw.githack.com/sooody/milestone-gate/main/frontend/index.html
- Contract (Studio testnet): 0x0989Cf49a3bb3D78Ad22aBEcdB7E35E51CC3f1Bb
  https://explorer-studio.genlayer.com/address/0x0989Cf49a3bb3D78Ad22aBEcdB7E35E51CC3f1Bb
- Demo txs: deployment.json in the repo. Two milestones against the
  public UptimeBond README as evidence — first ACCEPTED and paid, second
  REJECTED when I deliberately submitted example.com, then ACCEPTED after
  resubmitting the real evidence. Both verdicts and the resubmission loop
  are on-chain, final stats show 0.02 GEN paid out, nothing left escrowed.
- Video: placeholder, to record
- X post: placeholder, to post

## Why GenLayer, specifically

The acceptance decision is reading live web evidence against a
natural-language spec. That is the product. Take GenLayer away and you're
back to a trusted reviewer holding escrow keys.

## Where it goes next

Batch milestones for multi-stage grants, evidence bundles (repo plus demo
judged together), a bonded appeal path for borderline rejections, then
Bradbury/mainnet with a keeper triggering verifications. A small fee on
accepted payouts covers running costs; grant programs already spend far
more than that on committee time.
