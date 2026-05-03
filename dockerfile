# image officielle Python
FROM python:3.10-slim

# dossier de travail
WORKDIR /app

# copier les fichiers
COPY . .

# installer dépendances
RUN pip install --no-cache-dir -r requirements.txt

# exposer port Flask
EXPOSE 5000

# lancer app
CMD ["python", "app.py"]