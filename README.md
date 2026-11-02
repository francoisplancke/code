# Diagnostic HTTP CloudFront (opt-in)

Installer `debug_headers.py` à la racine du dépôt et ajouter dans `app.py` :

```python
from debug_headers import register_debug_headers

app = Flask(__name__)
register_debug_headers(app)
```

Définir `LEGAL_ENABLE_DEBUG_HEADERS=1` dans l'environnement **du processus Gunicorn**, puis redémarrer le service. Sans la valeur littérale `1`, la route n'est pas enregistrée (404). Si elle est activée, seules les connexions dont `request.remote_addr` est `127.0.0.1` ou `::1` sont admises ; autres : 403.

Tester directement sur le serveur, sans CloudFront :

```bash
curl -sS -H 'CloudFront-Viewer-Address: [2001:db8::1]:54321' http://127.0.0.1:8000/__debug/headers
```

**Attention** : si Apache relaie vers Gunicorn via loopback, toutes les requêtes proxifiées peuvent sembler locales ! Interdire `/__debug/` au niveau d'Apache et CloudFront, ou mieux, ne l'activer que pour un diagnostic temporaire et utiliser un secret supplémentaire pour tout accès passant par Apache. Ne pas publier le JSON : les headers peuvent contenir des cookies et des jetons.

Tests : `PYTHONPATH=. python -m unittest discover -s tests/unit -p test_debug_headers.py -v` (Flask requis).
