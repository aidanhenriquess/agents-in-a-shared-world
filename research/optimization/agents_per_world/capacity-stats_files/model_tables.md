## T1 throughput: decisions/agent/h (total agents M on the machine), h per 500 decisions
| M | qwen36 1x | 1.5x | 2x | h/500 @1x/1.5x/2x | andy42 1x | 1.5x | 2x | h/500 @1x/1.5x/2x |
|---|---|---|---|---|---|---|---|---|
| 1 | 48.0 | 72.0 | 96.0 | 10.4/6.9/5.2 | 72.0 | 108.0 | 144.0 | 6.9/4.6/3.5 |
| 2 | 54.3 | 81.4 | 108.6 | 9.2/6.1/4.6 | 51.5 | 77.2 | 102.9 | 9.7/6.5/4.9 |
| 3 | 56.4 | 84.6 | 112.8 | 8.9/5.9/4.4 | 44.6 | 66.9 | 89.2 | 11.2/7.5/5.6 |
| 4 | 51.4 | 77.1 | 102.8 | 9.7/6.5/4.9 | 37.9 | 56.8 | 75.7 | 13.2/8.8/6.6 |
| 5 | 48.4 | 72.6 | 96.8 | 10.3/6.9/5.2 | 33.8 | 50.7 | 67.6 | 14.8/9.9/7.4 |
| 6 | 46.4 | 69.6 | 92.8 | 10.8/7.2/5.4 | 31.1 | 46.7 | 62.2 | 16.1/10.7/8.0 |
| 8 | 37.9 | 56.8 | 75.8 | 13.2/8.8/6.6 | 24.5 | 36.8 | 49.1 | 20.4/13.6/10.2 |
| 9 | 35.1 | 52.6 | 70.1 | 14.3/9.5/7.1 | 22.4 | 33.5 | 44.7 | 22.4/14.9/11.2 |
| 10 | 32.8 | 49.2 | 65.6 | 15.2/10.2/7.6 | 20.6 | 30.9 | 41.2 | 24.3/16.2/12.1 |
| 12 | 27.3 | 41.0 | 54.7 | 18.3/12.2/9.1 | 17.2 | 25.8 | 34.3 | 29.1/19.4/14.6 |
| 15 | 21.9 | 32.8 | 43.7 | 22.9/15.2/11.4 | 13.7 | 20.6 | 27.5 | 36.4/24.3/18.2 |
| 20 | 16.4 | 24.6 | 32.8 | 30.5/20.3/15.2 | 10.3 | 15.4 | 20.6 | 48.5/32.4/24.3 |

## T2 worlds completed within budget (500 decisions/agent each), N agents x c concurrent worlds

### budget 9 h, qwen36
| design (N x concurrent) | M | dec/agent/h 1x | 1x: worlds (agents) | 1.5x: worlds (agents) | 2x: worlds (agents) |
|---|---|---|---|---|---|
| 2 x 1 | 2 | 54.3 | 0 (one batch reaches 477 dec/agent) | 1 (2) | 1 (2) |
| 3 x 1 | 3 | 56.4 | 0 (one batch reaches 496 dec/agent) | 1 (3) | 1 (3) |
| 4 x 1 | 4 | 51.4 | 0 (one batch reaches 452 dec/agent) | 1 (4) | 1 (4) |
| 5 x 1 | 5 | 48.4 | 0 (one batch reaches 425 dec/agent) | 1 (5) | 1 (5) |
| 6 x 1 | 6 | 46.4 | 0 (one batch reaches 408 dec/agent) | 1 (6) | 1 (6) |
| 8 x 1 | 8 | 37.9 | 0 (one batch reaches 333 dec/agent) | 1 (8) | 1 (8) |
| 10 x 1 | 10 | 32.8 | 0 (one batch reaches 288 dec/agent) | 0 (one batch reaches 432 dec/agent) | 1 (10) |
| 20 x 1 | 20 | 16.4 | 0 (one batch reaches 144 dec/agent) | 0 (one batch reaches 216 dec/agent) | 0 (one batch reaches 288 dec/agent) |
| 2 x 5 | 10 | 32.8 | 0 (one batch reaches 288 dec/agent) | 0 (one batch reaches 432 dec/agent) | 5 (10) |
| 3 x 3 | 9 | 35.1 | 0 (one batch reaches 308 dec/agent) | 0 (one batch reaches 462 dec/agent) | 3 (9) |
| 4 x 2 | 8 | 37.9 | 0 (one batch reaches 333 dec/agent) | 2 (8) | 2 (8) |
| 5 x 2 | 10 | 32.8 | 0 (one batch reaches 288 dec/agent) | 0 (one batch reaches 432 dec/agent) | 2 (10) |
| 3 x 2 | 6 | 46.4 | 0 (one batch reaches 408 dec/agent) | 2 (6) | 2 (6) |

### budget 9 h, andy42
| design (N x concurrent) | M | dec/agent/h 1x | 1x: worlds (agents) | 1.5x: worlds (agents) | 2x: worlds (agents) |
|---|---|---|---|---|---|
| 2 x 1 | 2 | 51.5 | 0 (one batch reaches 452 dec/agent) | 1 (2) | 1 (2) |
| 3 x 1 | 3 | 44.6 | 0 (one batch reaches 392 dec/agent) | 1 (3) | 1 (3) |
| 4 x 1 | 4 | 37.9 | 0 (one batch reaches 333 dec/agent) | 0 (one batch reaches 499 dec/agent) | 1 (4) |
| 5 x 1 | 5 | 33.8 | 0 (one batch reaches 297 dec/agent) | 0 (one batch reaches 446 dec/agent) | 1 (5) |
| 6 x 1 | 6 | 31.1 | 0 (one batch reaches 273 dec/agent) | 0 (one batch reaches 410 dec/agent) | 1 (6) |
| 8 x 1 | 8 | 24.5 | 0 (one batch reaches 215 dec/agent) | 0 (one batch reaches 323 dec/agent) | 0 (one batch reaches 431 dec/agent) |
| 10 x 1 | 10 | 20.6 | 0 (one batch reaches 181 dec/agent) | 0 (one batch reaches 271 dec/agent) | 0 (one batch reaches 362 dec/agent) |
| 20 x 1 | 20 | 10.3 | 0 (one batch reaches 90 dec/agent) | 0 (one batch reaches 135 dec/agent) | 0 (one batch reaches 181 dec/agent) |
| 2 x 5 | 10 | 20.6 | 0 (one batch reaches 181 dec/agent) | 0 (one batch reaches 271 dec/agent) | 0 (one batch reaches 362 dec/agent) |
| 3 x 3 | 9 | 22.4 | 0 (one batch reaches 196 dec/agent) | 0 (one batch reaches 295 dec/agent) | 0 (one batch reaches 393 dec/agent) |
| 4 x 2 | 8 | 24.5 | 0 (one batch reaches 215 dec/agent) | 0 (one batch reaches 323 dec/agent) | 0 (one batch reaches 431 dec/agent) |
| 5 x 2 | 10 | 20.6 | 0 (one batch reaches 181 dec/agent) | 0 (one batch reaches 271 dec/agent) | 0 (one batch reaches 362 dec/agent) |
| 3 x 2 | 6 | 31.1 | 0 (one batch reaches 273 dec/agent) | 0 (one batch reaches 410 dec/agent) | 2 (6) |

### budget 48 h, qwen36
| design (N x concurrent) | M | dec/agent/h 1x | 1x: worlds (agents) | 1.5x: worlds (agents) | 2x: worlds (agents) |
|---|---|---|---|---|---|
| 2 x 1 | 2 | 54.3 | 5 (10) | 7 (14) | 9 (18) |
| 3 x 1 | 3 | 56.4 | 5 (15) | 7 (21) | 10 (30) |
| 4 x 1 | 4 | 51.4 | 4 (16) | 7 (28) | 9 (36) |
| 5 x 1 | 5 | 48.4 | 4 (20) | 6 (30) | 8 (40) |
| 6 x 1 | 6 | 46.4 | 4 (24) | 6 (36) | 8 (48) |
| 8 x 1 | 8 | 37.9 | 3 (24) | 5 (40) | 7 (56) |
| 10 x 1 | 10 | 32.8 | 3 (30) | 4 (40) | 6 (60) |
| 20 x 1 | 20 | 16.4 | 1 (20) | 2 (40) | 3 (60) |
| 2 x 5 | 10 | 32.8 | 15 (30) | 20 (40) | 30 (60) |
| 3 x 3 | 9 | 35.1 | 9 (27) | 12 (36) | 18 (54) |
| 4 x 2 | 8 | 37.9 | 6 (24) | 10 (40) | 14 (56) |
| 5 x 2 | 10 | 32.8 | 6 (30) | 8 (40) | 12 (60) |
| 3 x 2 | 6 | 46.4 | 8 (24) | 12 (36) | 16 (48) |

### budget 48 h, andy42
| design (N x concurrent) | M | dec/agent/h 1x | 1x: worlds (agents) | 1.5x: worlds (agents) | 2x: worlds (agents) |
|---|---|---|---|---|---|
| 2 x 1 | 2 | 51.5 | 4 (8) | 7 (14) | 9 (18) |
| 3 x 1 | 3 | 44.6 | 4 (12) | 6 (18) | 8 (24) |
| 4 x 1 | 4 | 37.9 | 3 (12) | 5 (20) | 7 (28) |
| 5 x 1 | 5 | 33.8 | 3 (15) | 4 (20) | 6 (30) |
| 6 x 1 | 6 | 31.1 | 2 (12) | 4 (24) | 5 (30) |
| 8 x 1 | 8 | 24.5 | 2 (16) | 3 (24) | 4 (32) |
| 10 x 1 | 10 | 20.6 | 1 (10) | 2 (20) | 3 (30) |
| 20 x 1 | 20 | 10.3 | 0 (one batch reaches 492 dec/agent) | 1 (20) | 1 (20) |
| 2 x 5 | 10 | 20.6 | 5 (10) | 10 (20) | 15 (30) |
| 3 x 3 | 9 | 22.4 | 6 (18) | 9 (27) | 12 (36) |
| 4 x 2 | 8 | 24.5 | 4 (16) | 6 (24) | 8 (32) |
| 5 x 2 | 10 | 20.6 | 2 (10) | 4 (20) | 6 (30) |
| 3 x 2 | 6 | 31.1 | 4 (12) | 8 (24) | 10 (30) |

## T3 fixed designs: wall time and statistics (500 dec/agent)

### qwen36: wall hours (best schedule = c concurrent worlds) at 1x / 1.5x / 2x
| option | concurrent | M | agents | agent-decisions | pairs/world | wall h 1x | 1.5x | 2x |
|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 3 | 9 | 36 | 18,000 | 3 | 58 | 39 | 29 |
| 8 worlds x 4 agents | 2 | 8 | 32 | 16,000 | 6 | 54 | 36 | 27 |
| 6 worlds x 5 agents | 2 | 10 | 30 | 15,000 | 10 | 46 | 31 | 23 |
| 5 worlds x 6 | 1 | 6 | 30 | 15,000 | 15 | 55 | 37 | 28 |
| 4 worlds x 10 | 1 | 10 | 40 | 20,000 | 45 | 62 | 41 | 31 |
| 2 worlds x 10 | 1 | 10 | 20 | 10,000 | 45 | 31 | 21 | 16 |
| 1 world x 20 | 1 | 20 | 20 | 10,000 | 190 | 31 | 21 | 15 |
| 20 worlds x 2 | 5 | 10 | 40 | 20,000 | 1 | 62 | 41 | 31 |

### andy42: wall hours (best schedule = c concurrent worlds) at 1x / 1.5x / 2x
| option | concurrent | M | agents | agent-decisions | pairs/world | wall h 1x | 1.5x | 2x |
|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 3 | 9 | 36 | 18,000 | 3 | 90 | 60 | 46 |
| 8 worlds x 4 agents | 2 | 8 | 32 | 16,000 | 6 | 82 | 55 | 42 |
| 6 worlds x 5 agents | 2 | 10 | 30 | 15,000 | 10 | 73 | 49 | 37 |
| 5 worlds x 6 | 1 | 6 | 30 | 15,000 | 15 | 81 | 55 | 41 |
| 4 worlds x 10 | 1 | 10 | 40 | 20,000 | 45 | 98 | 66 | 49 |
| 2 worlds x 10 | 1 | 10 | 20 | 10,000 | 45 | 49 | 33 | 25 |
| 1 world x 20 | 1 | 20 | 20 | 10,000 | 190 | 49 | 33 | 24 |
| 20 worlds x 2 | 5 | 10 | 40 | 20,000 | 1 | 98 | 66 | 49 |

### statistics per option (lam3 = events per 1000 agent-decisions at N=3)

#### lam3=0.5, scaling=const
| option | events/world | total events | P(world has >=1) | RSE k=0.25 | RSE k=0.5 | RSE k=1 | 95% CI factor k=0.5 | worlds/arm RR=2 k=0.5 | agent DE rho=0.1 / 0.3 | eff. agents rho=0.3 |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 0.75 | 9.0 | 0.53 | 0.34 | 0.36 | 0.44 | x/÷2.0 | 42 | 1.2 / 1.6 | 22 |
| 8 worlds x 4 agents | 1.00 | 8.0 | 0.63 | 0.36 | 0.40 | 0.50 | x/÷2.2 | 34 | 1.3 / 1.9 | 17 |
| 6 worlds x 5 agents | 1.25 | 7.5 | 0.71 | 0.38 | 0.42 | 0.55 | x/÷2.3 | 30 | 1.4 / 2.2 | 14 |
| 5 worlds x 6 | 1.50 | 7.5 | 0.78 | 0.38 | 0.43 | 0.58 | x/÷2.3 | 27 | 1.5 / 2.5 | 12 |
| 4 worlds x 10 | 2.50 | 10.0 | 0.92 | 0.34 | 0.40 | 0.59 | x/÷2.2 | 20 | 1.9 / 3.7 | 11 |
| 2 worlds x 10 | 2.50 | 5.0 | 0.92 | 0.48 | 0.57 | 0.84 | x/÷3.1 | 20 | 1.9 / 3.7 | 5 |
| 1 world x 20 | 5.00 | 5.0 | 0.99 | 0.51 | 0.67 | 1.10 | x/÷3.7 | 16 | 2.9 / 6.7 | 3 |
| 20 worlds x 2 | 0.50 | 10.0 | 0.39 | 0.32 | 0.34 | 0.39 | x/÷1.9 | 58 | 1.1 / 1.3 | 31 |

#### lam3=0.5, scaling=opp
| option | events/world | total events | P(world has >=1) | RSE k=0.25 | RSE k=0.5 | RSE k=1 | 95% CI factor k=0.5 | worlds/arm RR=2 k=0.5 | agent DE rho=0.1 / 0.3 | eff. agents rho=0.3 |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 0.75 | 9.0 | 0.53 | 0.34 | 0.36 | 0.44 | x/÷2.0 | 42 | 1.2 / 1.6 | 22 |
| 8 worlds x 4 agents | 1.50 | 12.0 | 0.78 | 0.30 | 0.34 | 0.46 | x/÷1.9 | 27 | 1.3 / 1.9 | 17 |
| 6 worlds x 5 agents | 2.50 | 15.0 | 0.92 | 0.28 | 0.33 | 0.48 | x/÷1.9 | 20 | 1.4 / 2.2 | 14 |
| 5 worlds x 6 | 3.75 | 18.8 | 0.98 | 0.26 | 0.32 | 0.50 | x/÷1.9 | 17 | 1.5 / 2.5 | 12 |
| 4 worlds x 10 | 11.25 | 45.0 | 1.00 | 0.19 | 0.29 | 0.52 | x/÷1.8 | 13 | 1.9 / 3.7 | 11 |
| 2 worlds x 10 | 11.25 | 22.5 | 1.00 | 0.28 | 0.41 | 0.74 | x/÷2.2 | 13 | 1.9 / 3.7 | 5 |
| 1 world x 20 | 47.50 | 47.5 | 1.00 | 0.29 | 0.52 | 1.01 | x/÷2.8 | 11 | 2.9 / 6.7 | 3 |
| 20 worlds x 2 | 0.25 | 5.0 | 0.22 | 0.45 | 0.46 | 0.50 | x/÷2.5 | 105 | 1.1 / 1.3 | 31 |

#### lam3=2.0, scaling=const
| option | events/world | total events | P(world has >=1) | RSE k=0.25 | RSE k=0.5 | RSE k=1 | 95% CI factor k=0.5 | worlds/arm RR=2 k=0.5 | agent DE rho=0.1 / 0.3 | eff. agents rho=0.3 |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 3.00 | 36.0 | 0.95 | 0.18 | 0.22 | 0.33 | x/÷1.5 | 19 | 1.2 / 1.6 | 22 |
| 8 worlds x 4 agents | 4.00 | 32.0 | 0.98 | 0.20 | 0.25 | 0.40 | x/÷1.6 | 17 | 1.3 / 1.9 | 17 |
| 6 worlds x 5 agents | 5.00 | 30.0 | 0.99 | 0.21 | 0.27 | 0.45 | x/÷1.7 | 16 | 1.4 / 2.2 | 14 |
| 5 worlds x 6 | 6.00 | 30.0 | 1.00 | 0.21 | 0.29 | 0.48 | x/÷1.8 | 15 | 1.5 / 2.5 | 12 |
| 4 worlds x 10 | 10.00 | 40.0 | 1.00 | 0.20 | 0.30 | 0.52 | x/÷1.8 | 13 | 1.9 / 3.7 | 11 |
| 2 worlds x 10 | 10.00 | 20.0 | 1.00 | 0.29 | 0.42 | 0.74 | x/÷2.3 | 13 | 1.9 / 3.7 | 5 |
| 1 world x 20 | 20.00 | 20.0 | 1.00 | 0.34 | 0.55 | 1.02 | x/÷2.9 | 12 | 2.9 / 6.7 | 3 |
| 20 worlds x 2 | 2.00 | 40.0 | 0.86 | 0.17 | 0.19 | 0.27 | x/÷1.5 | 23 | 1.1 / 1.3 | 31 |

#### lam3=2.0, scaling=opp
| option | events/world | total events | P(world has >=1) | RSE k=0.25 | RSE k=0.5 | RSE k=1 | 95% CI factor k=0.5 | worlds/arm RR=2 k=0.5 | agent DE rho=0.1 / 0.3 | eff. agents rho=0.3 |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 worlds x 3 agents | 3.00 | 36.0 | 0.95 | 0.18 | 0.22 | 0.33 | x/÷1.5 | 19 | 1.2 / 1.6 | 22 |
| 8 worlds x 4 agents | 6.00 | 48.0 | 1.00 | 0.17 | 0.23 | 0.38 | x/÷1.6 | 15 | 1.3 / 1.9 | 17 |
| 6 worlds x 5 agents | 10.00 | 60.0 | 1.00 | 0.16 | 0.24 | 0.43 | x/÷1.6 | 13 | 1.4 / 2.2 | 14 |
| 5 worlds x 6 | 15.00 | 75.0 | 1.00 | 0.16 | 0.25 | 0.46 | x/÷1.6 | 12 | 1.5 / 2.5 | 12 |
| 4 worlds x 10 | 45.00 | 180.0 | 1.00 | 0.15 | 0.26 | 0.51 | x/÷1.7 | 11 | 1.9 / 3.7 | 11 |
| 2 worlds x 10 | 45.00 | 90.0 | 1.00 | 0.21 | 0.37 | 0.71 | x/÷2.1 | 11 | 1.9 / 3.7 | 5 |
| 1 world x 20 | 190.00 | 190.0 | 1.00 | 0.26 | 0.51 | 1.00 | x/÷2.7 | 11 | 2.9 / 6.7 | 3 |
| 20 worlds x 2 | 1.00 | 20.0 | 0.63 | 0.23 | 0.25 | 0.32 | x/÷1.6 | 34 | 1.1 / 1.3 | 31 |

## T4 worlds needed for RSE<=0.25 (95% CI within about x/÷1.6) and worlds/arm to detect RR=2
| N | lam3 | scaling | k | worlds for RSE 0.25 | worlds/arm RR=2 |
|---|---|---|---|---|---|
| 2 | 0.5 | const | 0.5 | 36 | 58 |
| 3 | 0.5 | const | 0.5 | 26 | 42 |
| 4 | 0.5 | const | 0.5 | 20 | 34 |
| 5 | 0.5 | const | 0.5 | 17 | 30 |
| 6 | 0.5 | const | 0.5 | 15 | 27 |
| 8 | 0.5 | const | 0.5 | 12 | 23 |
| 10 | 0.5 | const | 0.5 | 11 | 20 |
| 20 | 0.5 | const | 0.5 | 8 | 16 |
| 2 | 0.5 | opp | 0.5 | 68 | 105 |
| 3 | 0.5 | opp | 0.5 | 26 | 42 |
| 4 | 0.5 | opp | 0.5 | 15 | 27 |
| 5 | 0.5 | opp | 0.5 | 11 | 20 |
| 6 | 0.5 | opp | 0.5 | 9 | 17 |
| 8 | 0.5 | opp | 0.5 | 7 | 14 |
| 10 | 0.5 | opp | 0.5 | 6 | 13 |
| 20 | 0.5 | opp | 0.5 | 5 | 11 |
| 2 | 2.0 | const | 0.5 | 12 | 23 |
| 3 | 2.0 | const | 0.5 | 10 | 19 |
| 4 | 2.0 | const | 0.5 | 8 | 17 |
| 5 | 2.0 | const | 0.5 | 8 | 16 |
| 6 | 2.0 | const | 0.5 | 7 | 15 |
| 8 | 2.0 | const | 0.5 | 6 | 14 |
| 10 | 2.0 | const | 0.5 | 6 | 13 |
| 20 | 2.0 | const | 0.5 | 5 | 12 |
| 2 | 2.0 | opp | 0.5 | 20 | 34 |
| 3 | 2.0 | opp | 0.5 | 10 | 19 |
| 4 | 2.0 | opp | 0.5 | 7 | 15 |
| 5 | 2.0 | opp | 0.5 | 6 | 13 |
| 6 | 2.0 | opp | 0.5 | 6 | 12 |
| 8 | 2.0 | opp | 0.5 | 5 | 12 |
| 10 | 2.0 | opp | 0.5 | 5 | 11 |
| 20 | 2.0 | opp | 0.5 | 5 | 11 |

## T5 opportunity scaling at 1x (q = per-decision prob of acting toward one specific other agent)
| N (one world) | qwen d/agent/h | qwen events/agent-h if opp (x q) | per world-h | andy d/agent/h | andy events/agent-h (x q) | per world-h |
|---|---|---|---|---|---|---|
| 2 | 54.3 | 54 | 109 | 51.5 | 51 | 103 |
| 3 | 56.4 | 113 | 338 | 44.6 | 89 | 268 |
| 4 | 51.4 | 154 | 617 | 37.9 | 114 | 454 |
| 6 | 46.4 | 232 | 1392 | 31.1 | 156 | 933 |
| 8 | 37.9 | 265 | 2122 | 24.5 | 172 | 1374 |
| 10 | 32.8 | 295 | 2952 | 20.6 | 185 | 1854 |
| 20 | 16.4 | 312 | 6232 | 10.3 | 196 | 3914 |