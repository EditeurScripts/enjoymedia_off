import pytest
from flask_login import login_user
from models import User, Post, db
from app import app

def test_index_page(client):
    """Test de la page d'accueil."""
    response = client.get('/')
    assert response.status_code == 200
    assert b'Enjoy m' in response.data

def test_login_required_pages(client):
    """Test que certaines pages nécessitent une connexion."""
    response = client.get('/admin')
    assert response.status_code == 302  # Redirection vers login

    response = client.get('/admin/users')
    assert response.status_code == 302

def test_login_logout(client):
    """Test de la connexion et déconnexion."""
    import time
    admin_username = f'admin_{int(time.time())}'
    with app.app_context():
        # Créer un utilisateur admin pour ce test
        admin = User(username=admin_username)
        admin.set_password('password')
        db.session.add(admin)
        db.session.commit()
    
    # Test de connexion avec mauvais identifiants
    response = client.post('/login', data={
        'username': 'wrong',
        'password': 'wrong'
    }, follow_redirects=True)
    assert b'identifiants invalides' in response.data

    # Test de connexion avec bons identifiants
    response = client.post('/login', data={
        'username': admin_username,
        'password': 'password'
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b'Administration' in response.data

    # Test de déconnexion
    response = client.get('/logout', follow_redirects=True)
    assert response.status_code == 200

def test_search(client):
    """Test de la fonctionnalité de recherche."""
    # Recherche sans terme
    response = client.get('/search')
    assert response.status_code == 200

    # Recherche avec un terme
    response = client.get('/search?q=test')
    assert response.status_code == 200

def test_404_error(client):
    """Test de la page 404."""
    response = client.get('/page-qui-n-existe-pas')
    assert response.status_code == 404
    assert b'Page non trouv' in response.data

def test_sitemap(client):
    """Test du sitemap XML."""
    response = client.get('/sitemap.xml')
    assert response.status_code == 200
    assert response.content_type == 'application/xml'
    assert b'<?xml version="1.0"' in response.data

def test_vote_endpoint(client):
    """Test du endpoint de vote."""
    with app.app_context():
        # Créer un article pour le test
        post = Post(
            titre='Test Post',
            slug='test-post',
            contenu='Test content',
            categorie='Test'
        )
        db.session.add(post)
        db.session.commit()
        post_id = post.id

    # Test vote like
    response = client.post(f'/vote/{post_id}/like')
    assert response.status_code == 200
    data = response.get_json()
    assert 'likes' in data
    assert 'dislikes' in data

    # Test vote dislike
    response = client.post(f'/vote/{post_id}/dislike')
    assert response.status_code == 200

    # Test action invalide
    response = client.post(f'/vote/{post_id}/invalid')
    assert response.status_code == 400

def test_share_endpoint(client):
    """Test du endpoint de partage."""
    with app.app_context():
        # Créer un article pour le test
        post = Post(
            titre='Test Post',
            slug='test-post',
            contenu='Test content',
            categorie='Test'
        )
        db.session.add(post)
        db.session.commit()
        post_id = post.id

    # Test partage valide
    response = client.post(f'/share/{post_id}/facebook')
    assert response.status_code == 200
    data = response.get_json()
    assert data['success'] == True

    # Test réseau invalide
    response = client.post(f'/share/{post_id}/invalid')
    assert response.status_code == 400