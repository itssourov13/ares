1. Target Validation       ─── Validates format, resolves DNS, checks reachability
 2. Technology Fingerprint  ─── whatweb, WAF detection, tech stack identification
 3. DNS Enumeration         ─── dnsx, DNS record analysis, zone transfers
 4. Subdomain Discovery     ─── subfinder + amass + assetfinder (passive + active)
 5. HTTP Probing            ─── httpx — live hosts, status codes, titles, tech
 6. Port Scanning           ─── naabu → nmap service/version detection
 7. Directory Discovery     ─── ffuf/gobuster/dirsearch — paths, files, backups
 8. Parameter Discovery     ─── Parameter analysis, fuzzing entry points
 9. JavaScript Analysis     ─── JS endpoint extraction, secret patterns
10. API Endpoint Discovery  ─── katana + gau + waybackurls → endpoint mapping
11. Secret Detection        ─── trufflehog — leaked credentials, tokens, keys
12. Config Review           ─── .git exposure, backup files, misconfigurations
13. Vulnerability Scanning  ─── nuclei — template-based CVE/ misconfig detection
14. Finding Correlation     ─── AI deduplication, merge related findings
15. Risk Prioritization     ─── CVSS scoring, business impact assessment
16. Report Generation       ─── Markdown + HTML + JSON + PDF
