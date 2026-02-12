import pytest
from models import User, Post, Comment, Tag, Person, db
from app import app
import time

def test_user_model():
    """Test du modèle User."""
    with app.app_context():
        # Créer un utilisateur
        username = f'testuser_model_{int(time.time())}'
        user = User(username=username, nom='Test', prenom='User')
        user.set_password('testpass')

        db.session.add(user)
        db.session.commit()

        # Vérifier que l'utilisateur a été créé
        assert user.id is not None
        assert user.username == username
        assert user.check_password('testpass')
        assert not user.check_password('wrongpass')

def test_post_model():
    """Test du modèle Post."""
    with app.app_context():
        # Créer un auteur
        username = f'author_post_{int(time.time())}'
        author = User(username=username, nom='Author', prenom='Post')
        author.set_password('pass')
        db.session.add(author)
        db.session.commit()

        # Créer un article
        slug = f'test-article-post-{int(time.time())}'
        post = Post(
            titre='Test Article Post',
            slug=slug,
            contenu='Test content',
            categorie='Test',
            auteur_id=author.id
        )
        db.session.add(post)
        db.session.commit()

        # Vérifier que l'article a été créé
        assert post.id is not None
        assert post.titre == 'Test Article Post'
        assert post.auteur.username == username

def test_comment_model():
    """Test du modèle Comment."""
    with app.app_context():
        # Créer un auteur et un article
        username = f'comment_author_test_{int(time.time())}'
        author = User(username=username, nom='Comment', prenom='Author')
        author.set_password('pass')
        db.session.add(author)

        slug = f'test-article-comment-test-{int(time.time())}'
        post = Post(
            titre='Test Article for Comment Test',
            slug=slug,
            contenu='Test content',
            categorie='Test',
            auteur_id=author.id
        )
        db.session.add(post)
        db.session.commit()

        # Créer un commentaire
        comment = Comment(
            auteur_nom='Test Commenter Model',
            contenu='Test comment model',
            post_id=post.id
        )
        db.session.add(comment)
        db.session.commit()

        # Vérifier que le commentaire a été créé
        assert comment.id is not None
        assert comment.auteur_nom == 'Test Commenter Model'
        assert comment.post.titre == 'Test Article for Comment Test'

def test_tag_model():
    """Test du modèle Tag."""
    with app.app_context():
        # Créer un tag
        name = f'test-tag-model-{int(time.time())}'
        slug = f'test-tag-model-slug-{int(time.time())}'
        tag = Tag(name=name, slug=slug)
        db.session.add(tag)
        db.session.commit()

        # Vérifier que le tag a été créé
        assert tag.id is not None
        assert tag.name == name
        assert tag.slug == slug

def test_person_model():
    """Test du modèle Person."""
    with app.app_context():
        # Créer une personne
        slug = f'john-doe-model-{int(time.time())}'
        person = Person(
            nom='Doe Model',
            prenom='John Model',
            slug=slug,
            bio='Test bio model',
            profession='Test profession model'
        )
        db.session.add(person)
        db.session.commit()

        # Vérifier que la personne a été créée
        assert person.id is not None
        assert person.nom == 'Doe Model'
        assert person.prenom == 'John Model'
        assert str(person) == '<Person John Model Doe Model>'