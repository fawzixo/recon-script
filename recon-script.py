#!/usr/bin/env bash
# ultimate_url_recon.sh
# 1. Enumerate Subdomains
# 2. Collect URLs using Gau, Waybackurls, and Katana
# 3. Clean with Uro
# 4. Filter into specific categories (WP, SQL, Configs, JS, etc.)

set -u
IFS=$'\n\t'

# --- Configuration ---
OUTDIR="recon_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUTDIR"

# Temporary and Master files
SUBS="$OUTDIR/subdomains.txt"
RAW_URLS="$OUTDIR/urls_raw.txt"
CLEAN_URLS="$OUTDIR/urls_master_clean.txt"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# --- 1. Check Dependencies ---
echo -e "${BLUE}[*] Checking for required tools...${NC}"
for tool in subfinder assetfinder gau waybackurls katana uro; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo -e "${RED}[!] Error: '$tool' is not installed. Please install it first.${NC}"
        exit 1
    fi
done

# --- 2. Input Handling ---
usage(){ echo -e "Usage: $0 <domain.com>"; exit 1; }
if [[ $# -eq 0 ]]; then usage; fi
TARGET="$1"

echo -e "${GREEN}[+] Target set to: $TARGET${NC}"
echo -e "${GREEN}[+] Output directory: $OUTDIR${NC}"

# --- 3. Subdomain Enumeration ---
echo -e "\n${YELLOW}[1/4] Enumerating Subdomains...${NC}"

# Run Subfinder
echo -e "    -> Running Subfinder..."
subfinder -d "$TARGET" -silent -all > "$SUBS" 2>/dev/null

# Run Assetfinder
echo -e "    -> Running Assetfinder..."
assetfinder --subs-only "$TARGET" >> "$SUBS"

# CRT.sh (Manual Pull)
echo -e "    -> Pulling from CRT.sh..."
curl -s "https://crt.sh/?q=%25.$TARGET&output=json" | jq -r '.[].name_value' 2>/dev/null | sed 's/\*\.//g' >> "$SUBS" || true

# Sort and Deduplicate Subdomains
sort -u "$SUBS" -o "$SUBS"
echo -e "${GREEN}[+] Found $(wc -l < "$SUBS") unique subdomains.${NC}"


# --- 4. Mass URL Collection ---
echo -e "\n${YELLOW}[2/4] Collecting ALL URLs (Gau + Wayback + Katana)...${NC}"
echo -e "    (This may take a while depending on the target size)"

# 1. GAU
echo -e "    -> Running GAU..."
cat "$SUBS" | gau --threads 10 --subs 2>/dev/null >> "$RAW_URLS"

# 2. Waybackurls
echo -e "    -> Running Waybackurls..."
cat "$SUBS" | waybackurls 2>/dev/null >> "$RAW_URLS"

# 3. Katana (Passive Mode)
echo -e "    -> Running Katana (Passive)..."
katana -list "$SUBS" -d 5 -ps -jc -kf all -silent 2>/dev/null >> "$RAW_URLS"

echo -e "${GREEN}[+] Raw URLs collected: $(wc -l < "$RAW_URLS" 2>/dev/null || echo 0)${NC}"


# --- 5. Cleaning with Uro ---
echo -e "\n${YELLOW}[3/4] Cleaning and Deduplicating with Uro...${NC}"
if [[ -s "$RAW_URLS" ]]; then
    cat "$RAW_URLS" | sort -u | uro > "$CLEAN_URLS"
    echo -e "${GREEN}[+] Total Unique, Cleaned URLs: $(wc -l < "$CLEAN_URLS")${NC}"
else
    echo -e "${RED}[!] No URLs found. Exiting.${NC}"
    exit 1
fi


# --- 6. Pattern Extraction / Filtering ---
echo -e "\n${YELLOW}[4/4] Filtering URLs into Categories...${NC}"

# Define Filters using Associative Array [FileName]="Regex"
declare -A FILTERS=(
    ["wordpress_urls.txt"]="wp-json|wp-content|wp-includes|xmlrpc.php"
    ["php_urls.txt"]="\.php"
    ["js_urls.txt"]="\.js"
    ["sql_db_urls.txt"]="\.sql|\.db|\.sqlite"
    ["configs_secrets.txt"]="\.env|\.ini|\.yml|\.yaml|\.config|\.xml|\.log|\.txt"
    ["api_endpoints.txt"]="/api/|/v1/|/v2/|/graphql|/swagger"
    ["admin_login.txt"]="admin|login|register|signin|dashboard"
    ["archives.txt"]="\.zip|\.tar|\.gz|\.rar|\.bak|\.old|\.swp"
    ["documents.txt"]="\.pdf|\.doc|\.xls|\.ppt"
)

for file in "${!FILTERS[@]}"; do
    pattern="${FILTERS[$file]}"
    echo -n "    -> Extracting $file... "

    # Grep the pattern from the master clean file
    grep -E -i "$pattern" "$CLEAN_URLS" > "$OUTDIR/$file" || true

    # Count results
    count=$(wc -l < "$OUTDIR/$file")
    if [[ "$count" -gt 0 ]]; then
        echo -e "${GREEN}($count found)${NC}"
    else
        echo -e "${RED}(0 found - deleting file)${NC}"
        rm "$OUTDIR/$file" 2>/dev/null
    fi
done

# Create an "Interesting Params" file (URLs with query strings)
echo -n "    -> Extracting interesting parameters... "
grep "=" "$CLEAN_URLS" > "$OUTDIR/params_only.txt" || true
echo -e "${GREEN}($(wc -l < "$OUTDIR/params_only.txt") found)${NC}"

echo -e "\n${GREEN}[*] Done! All results saved in: $OUTDIR${NC}"
ls -lh "$OUTDIR" | grep ".txt"
