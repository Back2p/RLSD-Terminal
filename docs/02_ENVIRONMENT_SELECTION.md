# Environment Selection for Terminal-RLSD

## 1. Selection criteria

For Terminal-RLSD v0, an environment is useful only if it provides more than terminal interaction. We need four properties:

1. **True multi-turn interaction** with environment state changes.
2. **Verifiable episode reward** suitable for PPO/GRPO.
3. **Practical RL rollout/training infrastructure**.
4. **A path to privileged teacher context** such as successful/reference trajectories or oracle solutions.

The fourth criterion is specific to RLSD and is the main reason environment choice differs from ordinary terminal-agent RL.

---

## 2. Candidate comparison

| Environment | Multi-turn env | Verifiable reward | RL training support | Oracle / successful trajectory path | RLSD v0 fit |
|---|---:|---:|---:|---:|---:|
| Endless Terminals | Yes | Yes | Yes, SkyRL/PPO | Yes, solution generation path | **Best first PoC** |
| SETA | Yes | Yes | Yes, GRPO-oriented infra | Possible, but less direct in main task format | Strong second-stage option |
| Terminal-World | Yes | Yes | Research training pipeline | Strong: teacher trajectories / guidelines conceptually fit RLSD | Very attractive conceptually; public implementation path less straightforward |
| TerminalTraj | Verified trajectories | Yes | Primarily trajectory/SFT-oriented | Strong: many verified successful trajectories | Good oracle/SFT source, not first online-RL harness |
| Terminal-Bench | Yes | Yes | Primarily evaluation benchmark | Reference solution exists | **Use as held-out evaluation, not primary training set** |

---

## 3. Recommended first environment: Endless Terminals

Endless Terminals is the most practical first proof-of-concept because the core pieces required by Terminal-RLSD already exist:

- terminal tasks in containerized environments;
- multi-turn agent interaction;
- final-state tests;
- binary episode-level reward;
- SkyRL-based PPO training path;
- solution-generation tooling for producing multiple attempts per task.

This lets the first implementation focus on one variable:

> Replace plain episode advantage broadcasting with RLSD token-level credit redistribution.

Rather than simultaneously designing a new terminal environment and a new RL trainer.

---

## 4. Planned data flow

For a task `x`:

1. Student interacts with the container:
   \[
   \tau=(x,a_1,o_1,\ldots,a_K,o_K)
   \]
2. Final-state test produces:
   \[
   R(\tau)\in\{0,1\}
   \]
3. Multiple rollouts for the same task produce a GRPO-style advantage `A_i`.
4. A successful reference trajectory for the same task is converted to an oracle guideline `c_oracle`.
5. The teacher scores the student's own action tokens under `(history + c_oracle)`.
6. RLSD converts trajectory-level advantage into token-level reweighted advantage.
7. SkyRL's normal actor loss consumes the new token-level advantage.

---

## 5. Privileged-information construction

The first version should **not** directly expose an exact successful command trace to the teacher if avoidable.

Reason: if the teacher sees the exact future/reference command tokens, increased `P_T` may reflect token leakage rather than meaningful semantic credit assignment.

Preferred v0 construction:

```text
successful verified trajectory
        ↓
solution strategy / guideline
        ↓
c_oracle
```

Example:

```text
Goal: make a web service respond on port 8080.

Key solution strategy:
- inspect the service configuration
- identify the incorrect listening port
- modify the relevant configuration
- validate the configuration
- restart the service
- verify the endpoint
```

A later ablation can compare guideline vs raw successful trajectory.

---

## 6. Task subset strategy

Do not train on all tasks first.

Start with roughly **50–200 tasks** and estimate base-model success rate before RL training.

Avoid tasks where rollout groups are nearly always:

- all failures (`success ≈ 0`), or
- all successes (`success ≈ 1`).

For binary reward GRPO, homogeneous groups provide weak or zero within-group advantage signal. A useful PoC subset should contain tasks where the base policy sometimes succeeds and sometimes fails.

A practical initial target is a broad middle-success region such as roughly `0.2–0.8`, to be refined empirically.

---

## 7. Minimal experiment

### Baseline

Multi-turn Endless Terminals + original SkyRL PPO/GRPO-style pipeline.

Token advantage effectively follows the episode/group advantage for valid action tokens.

### Treatment

Identical rollout, reward, model, task distribution and training budget, but use:

\[
\hat A_{i,k,j}=A_i\cdot\operatorname{clip}\left(\exp(\operatorname{sign}(A_i)\Delta_{i,k,j}),1-\epsilon_w,1+\epsilon_w\right)
\]

for agent-generated tokens.

### Keep fixed

- base model;
- task subset;
- rollout count/group size;
- maximum turns;
- verifier;
- optimizer/training budget;
- prompt format;
- environment configuration.

---

## 8. Evaluation plan

Use three levels:

1. **Training-task learning curve** — does RLSD improve optimization speed?
2. **Held-out Endless tasks** — does the gain generalize within environment family?
3. **Terminal-Bench** — does the learned credit-assignment improvement transfer to a stronger held-out terminal benchmark?

Terminal-Bench should be treated as evaluation rather than the primary RL training source.

---

## 9. Secondary environments

### SETA

Use after the PoC to test scalability and whether the method survives migration to a different GRPO-oriented terminal RL infrastructure.

### Terminal-World

Particularly interesting for future research because its teacher-guideline setup is conceptually close to RLSD privileged context. It may inspire a cleaner `c_oracle` design.

### TerminalTraj

Useful for:

- SFT warm-start;
- extracting successful trajectory patterns;
- studying different privileged-context representations.

It is not the preferred first online-RL harness.

---

## 10. Current decision

The current first-stage stack is:

```text
Endless Terminals
        ↓
SkyRL multi-turn rollout
        ↓
verifier / episode reward
        ↓
GRPO/PPO advantage
        ↓
RLSD token-level credit redistribution
        ↓
existing SkyRL actor loss
```

The next step is repository-level code auditing before any implementation.