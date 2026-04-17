# =============================
# IMPORTS
# =============================
import requests
from bs4 import BeautifulSoup
import pandas as pd
import re
import spacy
import networkx as nx
import unicodedata
from difflib import get_close_matches
import plotly.graph_objects as go
import numpy as np
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
import webbrowser

# =============================
# REPRODUCIBILITY
# =============================
random.seed(42)
np.random.seed(42)

nlp = spacy.load("en_core_web_sm")

# =============================
# LOADING RELEVANT SHEETS OF DATASET
# =============================
file_path = "data/raw/naatbatt-database-29sep2025.xlsx"

core_sheets = [
    "Raw Materials",
    "Battery Grade Materials",
    "Other Battery Components & Materials",
    "Electrode & Cell Manufacturing",
    "Module-Pack Manufacturing",
    "Recycling-Repurposing",
    "Equipment",
    "R&D",
    "Services & Consulting",
    "Modeling & Software",
    "Distributors",
    "Professional Services (NB)"
]

df_list = []
for sheet in core_sheets:
    try:
        df_temp = pd.read_excel(file_path, sheet_name=sheet)
        df_temp["stage"] = sheet
        df_list.append(df_temp)
    except:
        continue

firms_df = pd.concat(df_list, ignore_index=True)

firms_df = firms_df[firms_df["Company"].notna()]
firms_df["Company"] = firms_df["Company"].astype(str).str.strip()

# =============================
# COUNTRY CLEANING
# =============================
def clean_country(c):
    if pd.isna(c):
        return None
    return re.split(r'[;,/]', str(c))[0].strip()

def normalize_country(country):
    if country is None:
        return None
    return str(country).strip()

firms_df["Country"] = firms_df["HQ Country"].apply(clean_country)

battery_firms = list(set(firms_df["Company"].dropna()))
firm_country = dict(zip(firms_df["Company"], firms_df["Country"]))

print("\n=== DATASET INFO ===")
print("Total firms loaded:", len(battery_firms))

# =============================
# NAME NORMALIZATION
# =============================
def normalize_name(name):
    name = str(name).lower()
    name = unicodedata.normalize('NFKD', name)
    name = re.sub(r'[^\w\s]', '', name)
    name = re.sub(r'\b(inc|corp|ltd|limited|company|co|plc|group|holdings)\b', '', name)
    return re.sub(r'\s+', ' ', name).strip()

normalized_to_canonical = {
    normalize_name(f): f for f in battery_firms
}

def match_to_canonical(name):
    norm = normalize_name(name)

    if norm in normalized_to_canonical:
        return normalized_to_canonical[norm]

    for key in sorted(normalized_to_canonical):
        if norm in key or key in norm:
            return normalized_to_canonical[key]

    matches = get_close_matches(norm, normalized_to_canonical.keys(), n=1, cutoff=0.80)
    return normalized_to_canonical[matches[0]] if matches else None

# =============================
# RELATION DETECTION
# =============================
RELATION_KEYWORDS_MAP = {
    "joint venture": "partner",
    "partner": "partner",
    "partnership": "partner",
    "supply": "supplier",
    "supplier": "supplier",
    "offtake": "supplier",
    "customer": "customer",
    "buyer": "customer",
    "investment": "investor",
    "invests": "investor",
    "acquire": "acquirer",
    "acquisition": "acquirer"
}

def detect_relation_type(text):
    text = text.lower()
    for k, v in RELATION_KEYWORDS_MAP.items():
        if k in text:
            return v
    return "other"

def has_relation_keyword(text):
    return any(k in text.lower() for k in RELATION_KEYWORDS_MAP.keys())

def assign_direction(firms, relation_type):
    if len(firms) < 2:
        return None, None

    a, b = firms[0], firms[1]

    if relation_type == "supplier":
        return a, b
    elif relation_type == "customer":
        return b, a
    elif relation_type in ["investor", "acquirer"]:
        return a, b
    else:
        return a, b

# =============================
# REGIONS AND COUNTRIES
# =============================
COUNTRY_NORMALIZATION = {
    "United States": "US", "USA": "US", "U.S.": "US",
    "Korea": "South Korea", "S Korea": "South Korea",
    "Republic of Korea": "South Korea",
    "NE": "Netherlands"
}

def normalize_country(c):
    if c is None or (isinstance(c, float) and np.isnan(c)):
        return None
    c = str(c).strip()
    return COUNTRY_NORMALIZATION.get(c, c)

EU = {"Austria","Belgium","Bulgaria","Croatia","Cyprus","Czech Republic",
      "Denmark","Estonia","Finland","France","Germany","Greece","Hungary",
      "Ireland","Italy","Latvia","Lithuania","Luxembourg","Malta",
      "Netherlands","Poland","Portugal","Romania","Slovakia","Slovenia",
      "Spain","Sweden"}

ASIA = {"China","Japan","South Korea","India","Singapore","Taiwan","Turkey"}
NORTH_AMERICA = {"US","Canada","Mexico"}
SOUTH_AMERICA = {"Chile","Argentina","Brazil"}
AFRICA = {"South Africa","Morocco"}
AUSTRALIA = {"Australia"}
OTHER_EUROPE = {"UK","Switzerland","Norway","Serbia"}

def get_region(country):
    if country in EU:
        return "EU"
    elif country in ASIA:
        return "Asia"
    elif country in NORTH_AMERICA:
        return "North America"
    elif country in SOUTH_AMERICA:
        return "South America"
    elif country in AFRICA:
        return "Africa"
    elif country in AUSTRALIA:
        return "Australia"
    elif country in OTHER_EUROPE:
        return "Other Europe"
    else:
        return "Other"

region_colors = {
    "EU": "blue",
    "Asia": "red",
    "North America": "green",
    "South America": "purple",
    "Africa": "brown",
    "Australia": "yellow",
    "Other Europe": "orange",
    "Other": "gray"
}

# =============================
# SCRAPING
# =============================
KEYWORDS = [
    "battery supply chain",
    "lithium supply",
    "battery partnership",
    "joint venture",
    "supply agreement",
    "battery investment",
    "battery acquisition",
    "critical minerals battery"
]

BASE_URL = "https://www.prnewswire.com/search/news/?keyword={}"
HEADERS = {"User-Agent": "Mozilla/5.0"}

def get_links(keyword, pages=2):
    links = []
    for page in range(1, pages+1):
        try:
            r = requests.get(BASE_URL.format(keyword)+f"&page={page}",
                             headers=HEADERS, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                if "/news-releases/" in a["href"]:
                    links.append("https://www.prnewswire.com" + a["href"])
        except:
            continue
    return list(set(links))

def get_article_text(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        return " ".join(p.get_text() for p in BeautifulSoup(r.text, "html.parser").find_all("p"))
    except:
        return ""

def fetch_all_articles(links):
    texts = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = {ex.submit(get_article_text, u): u for u in links}
        for f in as_completed(futures):
            texts[futures[f]] = f.result()
    return texts

# =============================
# SNAPSHOT
# =============================
SNAPSHOT_PATH = "data/snapshots/prnewswire.json"

if os.path.exists(SNAPSHOT_PATH):
    print("Loading snapshot...")
    with open(SNAPSHOT_PATH, "r") as f:
        texts = json.load(f)
else:
    print("Scraping...")
    all_links = []
    for kw in KEYWORDS:
        all_links += get_links(kw)

    all_links = list(set(all_links))
    texts = fetch_all_articles(all_links)

    os.makedirs("data/snapshots", exist_ok=True)
    with open(SNAPSHOT_PATH, "w") as f:
        json.dump(texts, f)

# =============================
# EXTRACTION
# =============================
def extract_firms(text):
    doc = nlp(text)
    out = set()

    for ent in doc.ents:
        if ent.label_ == "ORG":
            name = ent.text.strip()

            if not name or name.lower() in ["nan", "none"]:
                continue

            m = match_to_canonical(name)

            if m is not None:
                out.add(m)

    return list(out)

def extract_relations(text, url):
    relations = []
    sentences = re.split(r'(?<=[.!?]) +', text)

    for s in sentences:
        if not has_relation_keyword(s):
            continue

        firms = extract_firms(s)

        if len(firms) >= 2:
            relation_type = detect_relation_type(s)
            src, tgt = assign_direction(firms, relation_type)

            if src and tgt and src != tgt:
                relations.append({
                    "source": src,
                    "target": tgt,
                    "article": url,
                    "relation": relation_type
                })
    return relations

# =============================
# PIPELINE
# =============================
all_relations = []
for url, text in texts.items():
    if text:
        all_relations += extract_relations(text, url)

df = pd.DataFrame(all_relations)
df = df.dropna(subset=["source", "target"])

if df.empty:
    print("No relations found.")
    exit()

df["pair"] = df.apply(lambda x: tuple(sorted([x["source"], x["target"]])), axis=1)
df = df.drop_duplicates(subset=["pair", "article"])
df["weight"] = 1

df_grouped = df.groupby(["source","target"]).agg(
    {"weight":"sum","relation":lambda x: list(set(x))}
).reset_index()

# =============================
# GRAPH
# =============================
G = nx.DiGraph()

for _, r in df_grouped.iterrows():
    G.add_edge(r["source"], r["target"],
               weight=r["weight"],
               relation=",".join(r["relation"]))
    
# =============================
# METRICS STORAGE
# =============================
metrics = {
    "coverage": {},
    "network": {},
    "validation": {},
    "dependency": {}
}

# =============================
# FEASIBILITY METRICS
# =============================

print("\n==============================")
print(" FEASIBILITY ASSESSMENT (PR NEWSWIRE)")
print("==============================")

# --- BASIC DATA COVERAGE ---
total_firms_base = len(battery_firms)
total_articles = len(texts)

relevant_articles = df["article"].nunique() if not df.empty else 0
total_relations = len(df)

print("\n--- DATA COVERAGE ---")
print("Total firms in reference dataset:", total_firms_base)
print("Total PR Newswire articles scraped:", total_articles)
print("Articles containing extracted relations:", relevant_articles)
print("Total extracted relations:", total_relations)

coverage = len(G.nodes()) / total_firms_base if total_firms_base else 0
metrics["coverage"]["firm_coverage"] = round(coverage, 3)
print("Firm coverage:", metrics["coverage"]["firm_coverage"])


# --- RELATION QUALITY ---
if not df.empty:
    relations_per_article = df.groupby("article").size()

    print("\n--- RELATION DENSITY ---")
    print("Avg relations per article:", round(relations_per_article.mean(), 2))
    print("Max relations in one article:", relations_per_article.max())
    print("Min relations in one article:", relations_per_article.min())

    pct_multi_entity = (relations_per_article >= 1).mean()
    print("Share of articles with ≥1 relation:", round(pct_multi_entity, 3))
else:
    print("\nNo relations extracted.")


# --- NETWORK STRUCTURE QUALITY ---
print("\n--- NETWORK STRUCTURE ---")
print("Graph is directed:", G.is_directed())
metrics["network"]["nodes"] = G.number_of_nodes()
metrics["network"]["edges"] = G.number_of_edges()
metrics["network"]["density"] = round(nx.density(G), 5)

print("Total nodes:", metrics["network"]["nodes"])
print("Total edges:", metrics["network"]["edges"])
print("Network density:", metrics["network"]["density"])


# --- REGION BIAS CHECK ---
regions = [
    get_region(firm_country.get(node))
    for node in G.nodes()
    if firm_country.get(node) is not None
]

region_counts = Counter(regions)

print("\n--- GEOGRAPHIC DISTRIBUTION ---")
for r, c in region_counts.items():
    print(f"{r}: {c}")

eu_share = region_counts.get("EU", 0) / len(G.nodes()) if G.nodes() else 0
print("\nEU share of network:", round(eu_share, 3))


# --- INTERPRETATION EXPORT ---

interpretation_text = """# Interpretation 

## Key Findings on Data Source (PR Newswire)

### 1. Precision vs Recall
PR Newswire provides **high precision but low recall** data.  
Relationships are explicit, but limited to publicly announced partnerships.

### 2. Coverage Limitations
Network coverage is partial relative to the global battery supply chain.  
Many firms never appear in press releases.

### 3. Geographic Bias
Geographic distribution is biased toward regions with stronger PR activity  
(especially the United States).

### 4. Nature of the Network
The extracted network acts more like **"visible corporate communications network"**  
rather than the full physical supply chain.

### 5. Implication for Analysis
- Suitable for mapping **strategic partnerships and investments**
- NOT sufficient for **complete industrial dependency modeling**
"""

output_path = "data/processed/interpretation.md"

with open(output_path, "w") as f:
    f.write(interpretation_text)

print(f"\nInterpretation saved to: {output_path}")

# =============================
# VISUALIZATION
# =============================
if G.number_of_nodes() == 0:
    print("Graph is empty - nothing to visualize")
else:

    pos = nx.spring_layout(G, k=1.2, iterations=300, seed=42)

    # =============================
    # EDGE LINES 
    # =============================
    edge_x = []
    edge_y = []

    for u, v in G.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x += [x0, x1, None]
        edge_y += [y0, y1, None]

    edge_trace = go.Scatter(
        x=edge_x,
        y=edge_y,
        mode="lines",
        line=dict(width=1, color="rgba(120,120,120,0.5)"),
        hoverinfo="none",
        name="Edges"
    )

    # =============================
    # REGION NODES
    # =============================
    region_traces = []

    def jitter(val, scale=0.015):
        return val + np.random.uniform(-scale, scale)

    for region, color in region_colors.items():

        x_vals, y_vals, labels, hover_text = [], [], [], []

        for node in G.nodes():
            country = firm_country.get(node)
            node_region = get_region(normalize_country(country))

            if node_region == region:
                x_vals.append(jitter(pos[node][0]))
                y_vals.append(jitter(pos[node][1]))
                labels.append(node)
                hover_text.append(f"{node}<br>{country}<br>{region}")

        region_traces.append(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                mode="markers+text",
                text=labels,
                textposition="top center",
                textfont=dict(size=8),
                hovertext=hover_text,
                hoverinfo="text",
                name=region,
                marker=dict(
                    size=11,
                    color=color,
                    line=dict(width=0.8, color="black")
                )
            )
        )

    # =============================
    # ARROW ANNOTATIONS (DIRECTION)
    # =============================
    arrow_annotations = []

    for u, v in G.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]

        arrow_annotations.append(
            dict(
                ax=x0,
                ay=y0,
                axref="x",
                ayref="y",
                x=x1,
                y=y1,
                xref="x",
                yref="y",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.2,
                arrowwidth=1,
                arrowcolor="rgba(80,80,80,0.6)"
            )
        )

    # =============================
    # FIGURE
    # =============================
    fig = go.Figure(
        data=[edge_trace] + region_traces,
        layout=go.Layout(
            title="Battery Supply Chain Network",
            width=1400,
            height=900,
            showlegend=True,
            hovermode="closest",
            xaxis=dict(showgrid=False, zeroline=False, visible=False),
            yaxis=dict(showgrid=False, zeroline=False, visible=False),
            annotations=arrow_annotations   
        )
    )

    os.makedirs("data/processed", exist_ok=True)
    file_path = os.path.abspath("data/processed/network.html")
    fig.write_html(file_path)

    webbrowser.open_new_tab("file:///" + file_path)

    print("Saved and opened:", file_path)

# =============================
# VALIDATION
# =============================
print("\n=== VALIDATION SAMPLE ===")

validation_path = "data/validation/validation_sample.csv"
os.makedirs("data/validation", exist_ok=True)

if not df.empty:

    # ONLY CREATES SAMPLE ONCE
    if not os.path.exists(validation_path):

        sample_size = min(15, len(df))
        validation_sample = df.sample(sample_size, random_state=42)

        validation_sample.to_csv(validation_path, index=False)

        print(f"Created validation sample ({sample_size})")
        print("Now open the file and add a 'correct' column (1/0)")

    else:
        print("Validation file already exists - NOT overwriting")


# =============================
# VALIDATION RESULTS
# =============================
if os.path.exists(validation_path):

    val_df = pd.read_csv(validation_path)

    # normalizing column names
    val_df.columns = val_df.columns.str.strip().str.lower()

    if "correct" in val_df.columns:

        # cleaning and converting to numeric
        val_df["correct"] = (
            val_df["correct"]
            .astype(str)              
            .str.strip()              
            .replace("", np.nan)      
        )

        val_df["correct"] = pd.to_numeric(val_df["correct"], errors="coerce")

        # dropping invalid rows
        val_df = val_df.dropna(subset=["correct"])

        if len(val_df) > 0:
            precision = val_df["correct"].mean()

            print("\n=== VALIDATION RESULTS ===")
            print("Validated samples:", len(val_df))
            metrics["validation"]["precision"] = round(precision, 3)
            print("Precision:", round(metrics["validation"]["precision"] * 100, 2), "%")

        else:
            print("No valid labeled rows found (after cleaning).")

    else:
        print("'correct' column missing - please label manually")


# =============================
# EU DEPENDENCY ANALYSIS
# =============================

# aggregate exposure of EU firms to different regions
print("\n=== EU DEPENDENCY (EDGE LEVEL) ===")

eu_edges = []

for u, v in G.edges():
    if get_region(normalize_country(firm_country.get(u))) == "EU":
        region_v = get_region(normalize_country(firm_country.get(v)))
        if region_v:
            eu_edges.append(region_v)

dep_counts = Counter(eu_edges)

total = sum(dep_counts.values())

print("\nEU firms depend on (edge count):")
for k, v in dep_counts.items():
    print(f"{k}: {v}")

if total > 0:
    non_eu = total - dep_counts.get("EU", 0)
    metrics["dependency"]["non_eu_share"] = round(non_eu / total, 3) if total > 0 else 0
    print("Share of non-EU dependencies:", metrics["dependency"]["non_eu_share"])

# firm-level dependency
print("\n=== EU DEPENDENCY (FIRM LEVEL) ===")

eu_firms = [
    n for n in G.nodes()
    if get_region(normalize_country(firm_country.get(n))) == "EU"
]

eu_only = []
mixed = []
non_eu_only = []

for firm in eu_firms:

    regions = set()

    for _, v in G.out_edges(firm):
        r = get_region(normalize_country(firm_country.get(v)))
        if r:
            regions.add(r)

    if len(regions) == 0:
        continue
    elif regions == {"EU"}:
        eu_only.append(firm)
    elif "EU" in regions:
        mixed.append(firm)
    else:
        non_eu_only.append(firm)

total_firms = len(eu_only) + len(mixed) + len(non_eu_only)

print("EU-only firms:", len(eu_only))
print("Mixed dependency firms:", len(mixed))
print("Non-EU dependent firms:", len(non_eu_only))

if total_firms > 0:
    print("\nShare EU-only:", round(len(eu_only)/total_firms, 3))
    print("Share mixed:", round(len(mixed)/total_firms, 3))
    print("Share non-EU only:", round(len(non_eu_only)/total_firms, 3))

# concentration risk
print("\n=== DEPENDENCY BY COUNTRY ===")

country_counts = Counter()

for u, v in G.edges():
    if get_region(normalize_country(firm_country.get(u))) == "EU":
        country = normalize_country(firm_country.get(v))
        if country:
            country_counts[country] += 1

for c, n in country_counts.most_common(10):
    print(f"{c}: {n}")

# single-supplier risk
print("\n=== SINGLE SUPPLIER RISK ===")

single_supplier_firms = []

for firm in eu_firms:
    suppliers = list(G.successors(firm))

    if len(suppliers) == 1:
        single_supplier_firms.append(firm)

print("EU firms with only ONE supplier:", len(single_supplier_firms))

# =============================
# EXPORTING METRICS TO MARKDOWN
# =============================
output_path = "data/processed/metrics.md"

with open(output_path, "w") as f:
    f.write("# Project Metrics\n\n")

    for section, values in metrics.items():
        f.write(f"## {section.upper()}\n")
        for k, v in values.items():
            f.write(f"- **{k}**: {v}\n")
        f.write("\n")

print(f"\nMetrics exported to: {output_path}")