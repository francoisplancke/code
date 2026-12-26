# Déploiement du correctif PostgreSQL

Archive prévue pour le projet Flask existant sous /srv/code.
Le correctif ne requiert aucune migration SQL ni nouvelle dépendance.
Les commandes Gunicorn restent identiques.

## Préparer le déploiement

Depuis le serveur, extraire l’archive dans un répertoire temporaire.

```bash
package_dir="$(mktemp -d)"
unzip correctif-postgresql-flask.zip -d "$package_dir"
cd /srv/code
diff -u app.py "$package_dir/app.py"
diff -u legal/db/postgres.py "$package_dir/legal/db/postgres.py"
```

Si le serveur contient des modifications locales à conserver, intégrer le
correctif à ces fichiers avant le déploiement. L’archive contient des fichiers
complets issus de la copie de travail.

## Installer et vérifier

Avec le compte autorisé à modifier /srv/code, sauvegarder les fichiers avant
de les remplacer. Garder la valeur de `backup_dir` pour un éventuel retour
arrière.

```bash
cd /srv/code
backup_dir="$(mktemp -d)"
cp --parents app.py legal/db/postgres.py "$backup_dir"
if [ -f legal/db/flask_connection.py ]; then
  cp --parents legal/db/flask_connection.py "$backup_dir"
fi

cp "$package_dir/app.py" app.py
cp "$package_dir/legal/db/postgres.py" legal/db/postgres.py
cp "$package_dir/legal/db/flask_connection.py" legal/db/flask_connection.py
.venv/bin/python -m py_compile app.py legal/db/postgres.py legal/db/flask_connection.py
sudo systemctl restart legal.service
sudo systemctl is-active legal.service
sudo journalctl -u legal.service -n 50 --no-pager
```

Vérifier sur le site que l’accueil et une URL d’article connue répondent 200.
Le test fourni peut être lancé dans la copie de développement avec pytest et
les dépendances du projet.

```bash
mkdir -p tests/unit
cp "$package_dir/tests/unit/test_app_postgres_recovery.py" tests/unit/
PYTHONPATH=. .venv/bin/python -m pytest -q tests/unit/test_app_postgres_recovery.py
```

## Retour arrière

```bash
cd /srv/code
cp "$backup_dir/app.py" app.py
cp "$backup_dir/legal/db/postgres.py" legal/db/postgres.py
if [ -f "$backup_dir/legal/db/flask_connection.py" ]; then
  cp "$backup_dir/legal/db/flask_connection.py" legal/db/flask_connection.py
else
  rm -f legal/db/flask_connection.py
fi
sudo systemctl restart legal.service
```
