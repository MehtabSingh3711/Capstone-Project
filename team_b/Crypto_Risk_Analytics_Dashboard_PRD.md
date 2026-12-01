# Product Requirements Document
## Cross-Chain Crypto Risk Analytics Dashboard (TRON, Ethereum, NFTs)

**Document type:** Capstone Project PRD / Implementation Plan
**Version:** 1.1 (simplified language, UPI removed)
**Status:** Draft for team review

---

## 1. Problem Statement

In India, crypto is taxed heavily (30% tax + 1% extra fee on every transfer, no way to offset losses). Because of this, a lot of crypto trading has moved off official exchanges and into direct person-to-person deals — mostly using USDT on the TRON network, because it has almost no fees. Some activity also happens on Ethereum, including NFTs.

This person-to-person layer isn't watched by anyone — no KYC, no reporting, nothing official tracks it. People say it's used to dodge tax and move money in shady ways, but there's no public tool that actually studies this.

**What we're building:** A dashboard that looks at public blockchain data (TRON + Ethereum + NFTs), flags wallets that look suspicious, and connects that to real-world signals of people cashing out to rupees — all shown to an investigator in one place.

## 2. Goals

| Goal | How we'll know it worked |
|---|---|
| Score how "risky" a wallet or group of wallets looks | A working AI model, checked against a known-good research dataset |
| Spot when the same person is using both a TRON wallet and an Ethereum wallet | A linking model, tested on made-up example cases we build ourselves |
| Catch fake NFT trades (people buying/selling to themselves) | A detector using known fake-trade patterns |
| Connect risky wallets to real cash-out activity | A model that matches wallet activity timing to public "sell crypto for cash" ads |
| Give investigators a usable dashboard | Search, risk scores, graph view, alerts, notes |
| Be upfront about what's real data and what isn't | Clear write-up in the final report |

## 3. Non-Goals (things we are explicitly NOT doing)

- We are **not** claiming to catch terror funding or political funding. We have no proof/data for either of those specific things — nobody does. We're flagging suspicious money-movement patterns, not motives.
- We are **not** tracking real bank or UPI transfers. Bank data is private and nobody outside a bank can access it. We only use **public** ads (explained in Section 5) as a stand-in signal for cash-outs.
- We are **not** building something connected to a live exchange or bank. This is a research project running on data we pull ourselves, not a live production system.
- We are **not** trying to catch things instantly. Checking every few minutes is fine — we don't need instant alerts.
- We are **not** naming or accusing real people. We only show wallet addresses and risk scores, not identities.

## 4. What We're Covering

### 4.1 TRON (USDT transfers)
The main network Indians actually use for P2P crypto deals, because fees are almost zero. This is our main focus for risk scoring and cash-out matching.

### 4.2 Ethereum (transfers + NFTs)
Second network — used to (a) check if a TRON wallet's owner is also active on Ethereum, and (b) look at NFTs, which can be used to sneak money around by faking art/collectible sales.

### 4.3 NFT fake trading
Someone buying and selling an NFT to themselves (using two wallets they control) to move money or fake demand. We use known detection patterns from existing research for this — we're applying a known method, not inventing a new one.

## 5. Data — What's Real, What's Not

| What we need | Where it comes from | Real or not? |
|---|---|---|
| A base "risky vs. not risky" wallet dataset to train our model | Elliptic++ (a public Bitcoin transaction dataset, ~200K wallets already labeled) | **Real, labeled.** Different blockchain (Bitcoin, not TRON), so we use it to build and test our method, then apply that method to TRON/Ethereum. |
| Starting list of "known bad" wallets on TRON/Ethereum | Government sanctions lists (OFAC), scam-tracking sites (CryptoScamDB), publicly known dark-web market wallets, known exchange wallets | **Real, but small.** We use these as starting points and spread the risk score outward to connected wallets. |
| TRON transaction data | TronGrid (a free public TRON data API) | **Real** — public blockchain data. |
| Ethereum + NFT transaction data | Etherscan / Alchemy (free public Ethereum data APIs) | **Real** — public blockchain data. |
| Fake-NFT-trade detection method | Published research papers (2024-2025) that already figured out common fake-trade patterns | **Real method, borrowed** — we're applying it to new (India-linked) data, not inventing it. |
| Cash-out signal | Public P2P ads (like Binance P2P) — explained below | **Real, public**, but we need to double check the platform's rules allow this before committing to it (see Risks). |

**What is a "P2P ad" and why does it matter?**
Apps like Binance have a built-in marketplace — like OLX, but for crypto. Someone posts: *"Selling 500 USDT for ₹42,000."* A buyer sends the rupees directly (outside the blockchain, so we never see this part), and the seller releases the USDT on-chain. These ads are public — anyone can see them.

So the idea is: if a wallet we've flagged as risky suddenly moves a big chunk of USDT, and around the same time a matching-size "sell USDT" ad shows up — that timing match is a strong hint that wallet is cashing out. We never see the actual bank transfer. We're just matching **on-chain activity timing** to **public ad timing**, like noticing someone leave a warehouse with a box, then seeing a matching "box for sale" listing pop up nearby.

### 5.1 Data honesty note (put this near-word-for-word in the final report)

Our risk model is trained on a real, labeled dataset (Elliptic++) and then applied to TRON and Ethereum using known-bad address lists as starting points, spread across connected wallets — because no fully labeled TRON/Ethereum dataset exists publicly. Our NFT fake-trade detector uses existing published methods applied to new data, not a method we invented. We make no claim about catching terror funding, political funding, or identifying real people — we only produce risk scores based on money-movement patterns. Our cash-out signal comes from public P2P ads only; we never access or claim to access bank or UPI data.

## 6. Tech Stack (tools we'll use)

| Layer | Tools |
|---|---|
| Language | Python |
| Getting blockchain data | TronGrid API (TRON), Etherscan / Alchemy API (Ethereum) |
| Data handling | Pandas, NumPy |
| Building/analyzing the wallet graph | NetworkX, Neo4j (for storing large graphs) |
| The AI risk model | PyTorch Geometric or DGL (both are graph-AI libraries) |
| Reading P2P ad text for red flags | scikit-learn, or a small text-classification model |
| Backend | FastAPI |
| Dashboard | React + a graph-visualization library (Cytoscape.js or D3), or Streamlit if we need something faster to build |
| Database | PostgreSQL (regular data), Neo4j (graph data) |
| Hosting | AWS EC2 + S3 |
| Code sharing | Git + GitHub |
| Tracking experiments | Jupyter/Colab, optionally MLflow |
| Task tracking | GitHub Projects or Trello |

## 7. How It All Fits Together

```
[Blockchain data: TronGrid, Etherscan/Alchemy]      [Public P2P ads]
        |                                                |
        v                                                v
[Combine into one shared wallet/transaction graph]
        |
        v
[Extract useful signals] --> money movement speed, connections to known-bad wallets, NFT trade patterns
        |
        v
[Models]
   |-- Risk score model (trained on Elliptic++, applied to TRON + Ethereum)
   |-- Same-person-across-chains linker
   |-- Fake NFT trade detector
   |-- Cash-out timing matcher (wallet activity <-> P2P ads)
        |
        v
[Scoring service] (FastAPI)
        |
        v
[Dashboard] (React + graph view)
   |-- Search a wallet or group of wallets
   |-- See its risk score and why it was flagged
   |-- See connections across chains and NFT trades
   |-- See matched cash-out timing
   |-- Alerts + case notes for investigators
        |
        v
[Database] (PostgreSQL + Neo4j)
```

## 7.1 Dashboard Screens

### Screen 1 — Home
- How many wallets checked today, how many flagged, split by TRON / Ethereum / NFT
- A chart of flags over time
- Top 5 riskiest wallets right now

### Screen 2 — Wallet Risk Screen
- Search any wallet address
- See its risk score and *why* it was flagged (e.g., "2 steps away from a known-bad wallet, moves money unusually fast")
- Full transaction history and a graph of who it's connected to

### Screen 3 — Cross-Chain Match Screen
- See pairs of TRON + Ethereum wallets that look like the same person
- See the evidence (shared funding source, similar timing, same exchange used)
- A confidence score — clearly labeled as a best guess, not certain

### Screen 4 — Fake NFT Trades Screen
- Heatmap of which NFT collections have the most fake-trade activity
- Each flagged trade shows which pattern matched (self-trade, back-and-forth, etc.)
- Check if that wallet also shows up in a TRON/Ethereum risk flag

### Screen 5 — Cash-Out Match Screen
- Timeline showing a flagged wallet's activity next to matching P2P ads
- Any red-flag wording spotted in the ad text (e.g., "no ID needed")

### Screen 6 — Alerts & Case Notes
- Live list of newly flagged wallets
- Click one to open a case file: activity history, notes box, status (open/reviewing/closed/false alarm)
- Marking something as a false alarm gets logged, so we can show improvement over time

### Screen 7 — Model Stats (for us, not investigators)
- How accurate the risk model is, tested against Elliptic++
- How accurate the cross-chain matching is on our test cases
- Which signals matter most to each flag (so it's not a black box)

### Design notes
- Always show *why* something was flagged next to the score — a number with no reason isn't useful.
- Use the same red/yellow/green coloring everywhere for risk level.
- Build Screen 2 (wallet search + graph) first — it proves the whole pipeline works and looks good in a demo.

## 8. Team Structure (3 teams, 2 people each)

### Cross-Chain Linker — Blockchain Data + Risk Scoring
- Pull TRON and Ethereum data, build one shared graph format for both
- Train the risk-scoring AI model (using Elliptic++ to learn, then applying it with known-bad wallets as starting points)
- Second half of the year: build the "same person, two chains" linking model — this is our strongest original contribution
- Owns: risk scoring accuracy and write-up

### Risk Analytics Engine — Fake NFT Trades + Cash-Out Matching
- First half: apply known fake-NFT-trade detection methods to Ethereum NFT data linked to India-relevant wallets. Be clear in the report that this method already exists — we're applying it, not inventing it.
- First/second half: build the P2P ad monitoring tool + text reader for red-flag wording, match ad timing to Cross-Chain Linker's flagged wallets
- Second half: check if fake-NFT-trade wallets also show up in Cross-Chain Linker's cross-chain matches
- Owns: the "here's what's real vs. simulated" write-up for this part, and checking P2P platform rules before we start scraping

### Dashboard Integration — Dashboard + Putting It All Together
- First half: build the core dashboard — search, risk scores, graph view
- First/second half: build alerts and case notes (saved investigations, notes, exportable reports)
- Second half: add the NFT and cash-out matching screens, using Cross-Chain Linker and B's output
- Owns: agreeing on the data format with Cross-Chain Linker and B early, deployment, and the final demo

## 9. Timeline (full year, ~30 weeks)

### Phase 1 — Setup (Weeks 1-4)
- Get TronGrid and Etherscan/Alchemy access working
- Design one shared data format for both chains
- Set up GitHub, storage, database

### Phase 2 — Known-Bad Wallet List (Weeks 3-6)
- Get Elliptic++ dataset ready to use
- Collect OFAC, CryptoScamDB, and other known-bad address lists
- Decide how to spread risk scores from known-bad wallets to connected ones

### Phase 3 — Useful Signals (Weeks 5-9)
- Build graph signals: how connected a wallet is, how fast it moves money, distance to known-bad wallets
- Build NFT signals: trade loop patterns, shared funders across trades

### Phase 4 — First Working Risk Model (Weeks 7-11)
- Train and test the model on Elliptic++, see how well it does
- Apply it to TRON/Ethereum, test against our known-bad wallet list

### Phase 5 — NFT + Cash-Out Modules (Weeks 9-15)
- Build the fake-NFT-trade detector, test it
- Check P2P platform rules, then build the ad-monitoring tool and matching model

### Phase 6 — Cross-Chain Matching (Weeks 14-19)
- Build the "same person, two chains" model
- Build our own test cases to check accuracy (no public answer key exists for this, so we build one honestly and explain how)

### Phase 7 — Backend (Weeks 16-20)
- Build the scoring API
- Set up the database for wallets, scores, alerts, case notes

### Phase 8 — Dashboard (Weeks 18-24)
- Build every screen from Section 7.1
- Connect it to the backend

### Phase 9 — Put It All Together & Test (Weeks 24-27)
- Test the whole pipeline start to finish
- Fix any gaps between the three teams' parts
- Test with a full-size dataset

### Phase 10 — Final Report & Demo (Weeks 27-30)
- Write up final results and accuracy numbers
- Write the honesty/limitations section clearly
- Prepare a live demo (search a wallet, show cross-chain match, show fake NFT flag, show cash-out match, show an alert)
- Submit report and present

## 10. How We'll Measure Success

- **How well the risk model separates risky from normal wallets** — the main number we'll report, since risky wallets are rare and plain "accuracy" would be misleading
- **How accurate our cross-chain and NFT-to-cluster matches are on our own test cases** — since no public answer key exists, we build our own and explain exactly how, honestly
- **How well the fake-NFT detector performs** against known patterns from research, applied to our data
- **False alarm rate** — too many wrong flags makes the tool useless for a real investigator
- **How often a flagged wallet's activity actually lines up with a matching P2P ad**

## 11. Risks & How We'll Handle Them

| Risk | What we'll do about it |
|---|---|
| Our risk model is trained on Bitcoin data (Elliptic++) but used on TRON/Ethereum — might not transfer well | Be upfront in the report about how well (or badly) this transfer works, don't oversell it |
| No public answer key exists for cross-chain matching or for terror/political funding | Never claim to detect terror/political funding; for cross-chain matching, build our own test cases and explain exactly how we built them |
| P2P ad scraping might break platform rules | Check this early (Phase 1-5), before Risk Analytics Engine commits months to it; have a backup plan (manually collected sample ads) if scraping isn't allowed |
| Fake-NFT-trade detection isn't a new idea — already published | Be upfront that we're applying an existing method, not inventing one — our new part is connecting it to on-chain wallet clusters |
| Cross-Chain Linker and B each have two fairly different jobs | Keep each team's first-half work to one main deliverable; treat the "connect everything together" work as second-half, not from week 1 |
| Delays connecting the 3 teams' parts | Lock the shared data format and API early (end of Phase 1) |
| Dashboard scope keeps growing | Lock the screen list (Section 7.1) before Phase 8 starts |

## 12. What We'll Deliver

- One combined TRON + Ethereum dataset, clearly documented (what's real, what's a starting guess), stored on S3/Neo4j
- A trained risk model with saved results and accuracy report
- The cross-chain matching tool, with our test-case method explained
- The fake-NFT-trade detector
- The cash-out (P2P ad) matching tool
- The backend API
- The finished dashboard, live on AWS
- A final report comparing what we planned vs. what we built
- A GitHub repo with everything documented

---
*This is a living document — update timelines and scope as the team progresses.*
