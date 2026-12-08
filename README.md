# Packed SWAR Knapsack — exact solver, least CPU

[![0/1 Knapsack Blitz: Fastest Solver Wins](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/rungkad1111/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/rungkad1111/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

An exact 0/1 knapsack solver in one Python 3.13 program (`main.py`,
standard library only), built for the
[0/1 Knapsack Blitz](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
bounty on make.fun, where entries that pass every hidden case rank by
least CPU time.

## How it works

Each case picks its cheapest exact method from its own bounds:

- **Everything fits** — the answer is the sum of the usable values.
- **Packed SWAR DP over capacities** — one DP cell per lane of a Python
  big integer, lane width sized from the case's total value, so a whole
  DP row update is a shift, an add and a lane-wise max in C.
- **Packed SWAR DP over values** — the same packing for least-weight-per
  -value, with a cap + 1 sentinel for unreachable lanes.
- **Meet in the middle** — subset enumeration per half with Pareto
  pruning after every item (falling back to plain enumeration when
  values are proportional to weights and almost nothing prunes), then a
  binary search across the halves.

When one weight repeats far more often than the capacity can ever take,
only the most valuable items of that weight are kept (and symmetrically
for values), which collapses cases like 20,000 items into a capacity
of 60 before the DP runs.

## Measured locally

Public examples 4/4 exact. Simulated hidden-suite shapes (1,500 small
cases, 20 capacity-DP cases, meet-in-the-middle at n = 26/28/30, value
DP at n = 500, 20,000 items into capacity 60) each solve in tens of
milliseconds on one core, well inside the per-test caps.
