import pytest
import os
import tempfile
from app import app, db
from models import User, Post, Comment

@pytest.fixture
def client():
    """Client de test pour l'application Flask."""
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['SECRET_KEY'] = 'test-secret-key'
    app.config['UPLOAD_FOLDER'] = tempfile.mkdtemp()

    with app.test_client() as client:
        with app.app_context():
            db.create_all()
            # Ne pas créer d'utilisateur admin ici
        yield client
        # Nettoyer après le test
        with app.app_context():
            db.session.remove()
            db.drop_all()

@pytest.fixture
def runner():
    """Runner de test pour les commandes Flask."""
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.app_context():
        db.create_all()
        yield app.test_cli_runner()