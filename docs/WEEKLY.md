# Weekly

The agent adds one section per week; the owner reads it on Sunday (H17) and answers in
`HUMAN_TODO.md`.

## Week of 21 December 2026

What happened. The coding agent wrote the code for M0 to M6 in one working session, from
`TASKS.md`. Everything is tested offline against fakes: the fake model, the invented demo
companies, a fake streaming server and a small inline XBRL fixture. CI is green on every
commit except one (T408), which the next commit fixed. Nothing has been measured. No
number in this repository comes from a study run, because none has run yet (rule 4).

Where things stand:

- Done (`[x]`, 28 tasks): parts that need no data, no GPU and no owner decision. These
  include the analyst arms, the site, the Action, the skill, the environment, the
  serving wrapper, the drills and the build record.
- Built, waiting (`[~]`, 41 tasks): the code exists and is tested. What is missing is
  real data, a GPU run, or the owner's step. Each task's status line says which.
- Open: T412 (optional live Space) and M7. M7 stays closed until after launch, when you
  pick at most two tasks from it (H19).

What blocks the most, in order:

1. Network for the session (H3): the SEC hosts, arXiv and the ACL Anthology. Without
   them there is no real snapshot (T004, T005, T008, T102) and T001 cannot finish its
   reading.
2. `SEC_USER_AGENT` (H2).
3. The Kaggle account and token (H3). These start the free-GPU path (T007). After them
   come the model choice (H5) and the registrations (H7).
4. Two decisions already in `HUMAN_TODO.md`: how the referee was written (T110), and the
   narrower claim for Study 2 (T001, finding 3).

What the agent did not do: post anything, create accounts, change settings or secrets,
start workflows, or spend money (rule 8).
