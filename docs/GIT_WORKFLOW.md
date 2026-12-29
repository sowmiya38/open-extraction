# Git Workflow Guide (Beginner-Friendly)

Each laptop has its own dedicated branch: `laptop-1`, `laptop-2`, `laptop-3`, `laptop-4`, `laptop-5`.  
**Never push individual extraction work directly to `main`.**

## 1. First-Time Setup (Clone & Checkout Your Branch)

```bash
git clone https://github.com/sowmiya38/open-extraction.git
cd open-extraction
git checkout laptop-X
```
*(Replace `laptop-X` with your assigned branch, e.g., `laptop-2`.)*

## 2. Pulling Latest Updates

```bash
git pull origin laptop-X
```

## 3. Committing & Pushing Your Extraction Output

Once your extraction finishes (or at checkpoints):

```bash
git status
git add output/
git commit -m "Complete extraction for laptop-X"
git push origin laptop-X
```

## 4. Final Consolidation (After All 5 Laptops Finish)

Once all 5 branches (`laptop-1`..`laptop-5`) are pushed and verified:

```bash
git checkout main
git pull origin main
git merge laptop-1
git merge laptop-2
git merge laptop-3
git merge laptop-4
git merge laptop-5
git push origin main
```
