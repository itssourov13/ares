#!/bin/bash
for dir in src/ares/tools/network src/ares/tools/web src/ares/tools/recon src/ares/tools/exploit src/ares/tools/misc src/ares/parsers src/ares/executors src/ares/agent src/ares/memory src/ares/plugins src/ares/models src/ares/assessment src/ares/reporting/templates src/ares/ui src/ares/llm src/ares/config src/ares/utils tests docs/api examples
do
    mkdir -p "$dir"
    touch "$dir/__init__.py"
done
echo "Tree created!"
