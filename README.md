# Correctif CloudFront-Viewer-Address IPv6:port (sans crochets)

Remplace uniquement `client_ip.py` dans la racine du projet. `app.py` doit déjà appeler `get_client_ip` (correctif précédent).

```bash
cd ~/code
unzip -o /chemin/vers/cloudfront_ipv6_port_fix.zip -d /tmp/cloudfront_ipv6_port_fix
cp client_ip.py client_ip.py.bak
cp /tmp/cloudfront_ipv6_port_fix/client_ip.py ./client_ip.py
mkdir -p tests/unit
cp /tmp/cloudfront_ipv6_port_fix/tests/unit/test_client_ip.py tests/unit/
PYTHONPATH=. python3 -m unittest discover -s tests/unit -p test_client_ip.py -v
sudo systemctl restart legal.service
```

Vérifier après une nouvelle recherche :

```sql
SELECT created_at, ip_address FROM search_query_log ORDER BY created_at DESC LIMIT 5;
```

Sécurité : l'en-tête est fiable uniquement si l'origine n'est pas accessible directement ou si le proxy le filtre. `LEGAL_TRUST_CLOUDFRONT_VIEWER_ADDRESS=0` désactive sa prise en compte.

Note : les IPv6 sans crochets sont ambiguës en général ; ici la séparation sur le dernier `:` est justifiée par le contrat CloudFront-Viewer-Address qui inclut un port source.
