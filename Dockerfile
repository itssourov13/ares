# =============================================================================
# ARES — Autonomous Recon & Exploitation System
# Multi-stage Docker build
# =============================================================================

# ---- Stage 1: Base ----
FROM kalilinux/kali-rolling AS base

LABEL maintainer="ARES Team <ares@hackerai.co>"
LABEL description="ARES AI-Powered Penetration Testing Framework"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ARES_HOME=/root/.ares

# Install system dependencies and security tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Python
    python3 \
    python3-pip \
    python3-venv \
    python3-dev \
    # Network tools
    nmap \
    dnsutils \
    netcat-openbsd \
    whois \
    # Web tools
    ffuf \
    gobuster \
    dirsearch \
    nikto \
    wafw00f \
    whatweb \
    # Recon tools
    subfinder \
    amass \
    naabu \
    # Exploitation
    sqlmap \
    # Utilities
    git \
    curl \
    wget \
    jq \
    ca-certificates \
    openssh-client \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install Go-based tools
RUN go env -w GOPATH=/opt/go && \
    go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest && \
    go install -v github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest && \
    go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest && \
    go install -v github.com/projectdiscovery/katana/cmd/katana@latest && \
    go install -v github.com/tomnomnom/assetfinder@latest && \
    go install -v github.com/tomnomnom/gau@latest && \
    go install -v github.com/tomnomnom/waybackurls@latest && \
    ln -s /opt/go/bin/* /usr/local/bin/

# Install Python-based tools
RUN pip install --break-system-packages trufflehog

# Update nuclei templates
RUN nuclei -update-templates 2>/dev/null || true

# ---- Stage 2: ARES Install ----
FROM base AS ares-build

WORKDIR /app

# Copy project files
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/

# Install ARES
RUN pip install --break-system-packages -e ".[ai,pdf]"

# ---- Stage 3: Runtime ----
FROM base AS runtime

COPY --from=ares-build /usr/local/lib/python3.*/dist-packages/ /usr/local/lib/python3.*/dist-packages/
COPY --from=ares-build /usr/local/bin/ares* /usr/local/bin/
COPY --from=ares-build /app /app

# Create ARES home directory
RUN mkdir -p /root/.ares/{config,logs,memory,plugins,reports,workspaces,cache}

WORKDIR /root/.ares

ENTRYPOINT ["ares"]
CMD ["--help"]
