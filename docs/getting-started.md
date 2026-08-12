## 🚀 Quick Start

```bash
# 1. Install ARES
git clone https://github.com/hackerai/ares.git
cd ares
pip install -e .

# 2. Configure your LLM provider
cp .env.example .env
# Edit .env with your API key

# 3. Run the interactive CLI
ares

# 4. Start an assessment
ares> target set example.com
ares> scan full
