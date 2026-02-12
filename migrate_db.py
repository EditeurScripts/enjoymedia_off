#!/usr/bin/env python3
"""
Script de migration pour ajouter les colonnes manquantes aux tables
Exécutez ce script une fois pour mettre à jour votre base de données existante.
"""

import sqlite3
import os

def migrate_database():
    """Ajoute les colonnes manquantes aux tables existantes."""
    db_path = os.path.join('instance', 'magazine.db')

    if not os.path.exists(db_path):
        print("Base de données non trouvée. Elle sera créée automatiquement au prochain lancement.")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Migration pour la table comment
        print("Vérification de la table comment...")
        cursor.execute("PRAGMA table_info(comment)")
        comment_columns = [column[1] for column in cursor.fetchall()]

        if 'is_approved' not in comment_columns:
            print("Ajout de la colonne is_approved à la table comment...")
            cursor.execute("ALTER TABLE comment ADD COLUMN is_approved BOOLEAN DEFAULT 1")
            print("Colonne is_approved ajoutée.")

        if 'parent_id' not in comment_columns:
            print("Ajout de la colonne parent_id à la table comment...")
            cursor.execute("ALTER TABLE comment ADD COLUMN parent_id INTEGER REFERENCES comment(id)")
            print("Colonne parent_id ajoutée.")

        # Migration pour la table favorite (si elle n'existe pas)
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='favorite'")
        if not cursor.fetchone():
            print("Création de la table favorite...")
            cursor.execute("""
                CREATE TABLE favorite (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES user(id),
                    post_id INTEGER NOT NULL REFERENCES post(id),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("Table favorite créée.")
        else:
            print("Table favorite existe déjà.")

        # Migration pour la table user - ajout du champ is_admin
        print("Vérification de la table user...")
        cursor.execute("PRAGMA table_info(user)")
        user_columns = [column[1] for column in cursor.fetchall()]

        if 'is_admin' not in user_columns:
            print("Ajout de la colonne is_admin à la table user...")
            cursor.execute("ALTER TABLE user ADD COLUMN is_admin BOOLEAN DEFAULT 0")
            print("Colonne is_admin ajoutée.")

        conn.commit()
        print("Migration terminée avec succès !")

        conn.close()

    except Exception as e:
        print(f"Erreur lors de la migration : {e}")
        if 'conn' in locals():
            conn.close()

if __name__ == '__main__':
    migrate_database()