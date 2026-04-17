# Mapping Energy Storage Value Chains Using NLP

## Project Overview

This project maps the global battery energy storage value chain using Natural Language Processing (NLP) and network analysis. It extracts inter-firm relationships from unstructured press releases and constructs a directed network of suppliers, customers, investors, and partners.

The objective is to analyze **geographic dependencies and EU exposure to non-EU suppliers** in the battery sector.

---

## Research Questions

1. Which data source is more feasible and informative for extracting supply chain relationships?
2. Where are the key supplier dependencies and concentration risks in the battery value chain?
3. How exposed are EU firms to non-EU suppliers in critical battery components?

---

## Data Sources

- NAATBatt Battery Supply Chain Database (relevant sheets only for structured firm reference dataset)
- PR Newswire press releases

---

## Methodology

### Data Collection
PR Newswire articles are retrieved with the use of keyword-based scraping. Results are stored locally for reproducibility.

### Named Entity Recognition (NER)
spaCy (`en_core_web_sm`) is used to extract organizations from text. Extracted entities are matched to a curated firm list by normalization (lowercasing, punctuation removal, suffix stripping) and relatively strict fuzzy string matching.

### Relationship Extraction
Sentence-level relationship extraction is performed with keyword triggers (**supplier, investment, acquisition, partnership, customer**). Directional logic is applied:
- Supplier → customer flow  
- Investor → target firm  
- Partnerships are treated as symmetric relationships  

### Network Construction
A directed graph is built using NetworkX:
- Nodes represent firms  
- Edges represent extracted relationships  
- Edge attributes include relationship type and weight  

### Geographic Mapping
Firms are mapped to countries and aggregated into regions (**EU, Asia, North America, and others**) to assess geographic dependency structures.

---

## Feasibility Assessment

Data quality is evaluated by:
- Number of retrieved articles  
- Share of articles containing valid relationships  
- Total extracted relationships  
- Extraction density per article  

All metrics are stored in:
**data/processed/feasibility_metrics.json**

---

## Validation

A random sample of extracted relationships is exported for manual evaluation:

**data/validation/validation_sample.csv**

Users can label a column (**correct: 1/0**) to compute precision metrics.

---

## Key Outputs

- Directed supply chain network  
- Interactive network visualization (HTML)  
- Geographic dependency mapping (**EU vs non-EU exposure**)  
- Structured relationship dataset (CSV)  

---

## Output Files

| File | Description |
|------|-------------|
| `relations.csv` | Cleaned firm-to-firm relationships |
| `network.gexf` | Graph file for Gephi |
| `network.html` | Interactive network visualization |
| `feasibility_metrics.json` | Data source evaluation metrics |
| `validation_sample.csv` | Manual validation dataset |

---

## How to Run

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python main.py

--- 

## Project Structure Note

The `src` folder contains the full PR Newswire pipeline implemented in `main.py`. No modularization was performed due to time constraints and the pipeline is included sequentially within a single script for clarity and reproducibility.