from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

db = SQLAlchemy()

# Table d'association pour les articles et personnes
article_people = db.Table('article_people',
    db.Column('post_id', db.Integer, db.ForeignKey('post.id'), primary_key=True),
    db.Column('person_id', db.Integer, db.ForeignKey('person.id'), primary_key=True)
)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(150), nullable=False)
    nom = db.Column(db.String(100), nullable=True)
    prenom = db.Column(db.String(100), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    instagram = db.Column(db.String(200), nullable=True)
    twitter = db.Column(db.String(200), nullable=True)
    facebook = db.Column(db.String(200), nullable=True)
    linkedin = db.Column(db.String(200), nullable=True)
    photo_profil = db.Column(db.String(500), nullable=True)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    contenu = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    categorie = db.Column(db.String(100), nullable=False)
    date_publication = db.Column(db.DateTime, default=datetime.utcnow)
    description = db.Column(db.String(300), nullable=True)
    keywords = db.Column(db.String(200), nullable=True)
    auteur_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)

    auteur = db.relationship('User', backref='posts')
    people = db.relationship('Person', secondary=article_people, backref='posts')

    def __repr__(self):
        return f'<Post {self.titre}>'

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    auteur_nom = db.Column(db.String(100), nullable=False)
    contenu = db.Column(db.Text, nullable=False)
    date_publication = db.Column(db.DateTime, default=datetime.utcnow)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('comment.id'), nullable=True)  # Pour les commentaires imbriqués
    is_approved = db.Column(db.Boolean, default=True)  # Par défaut approuvé, peut être changé pour modération

    post = db.relationship('Post', backref='comments')
    parent = db.relationship('Comment', remote_side=[id], backref='replies')

    def __repr__(self):
        return f'<Comment by {self.auteur_nom}>'

class View(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, default=lambda: datetime.utcnow().date())
    count = db.Column(db.Integer, default=1)

    def __repr__(self):
        return f'<View {self.date}: {self.count}>'

class Visit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ip = db.Column(db.String(45), nullable=False)  # IPv6 max 45 chars
    date = db.Column(db.Date, default=lambda: datetime.utcnow().date())

    def __repr__(self):
        return f'<Visit {self.ip} on {self.date}>'

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # Allow anonymous?
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # 'like' or 'dislike'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='likes')
    post = db.relationship('Post', backref='likes')

    def __repr__(self):
        return f'<Like {self.type} by {self.user_id} on {self.post_id}>'

class ArticleView(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    ip = db.Column(db.String(45), nullable=False)
    date = db.Column(db.Date, default=lambda: datetime.utcnow().date())

    post = db.relationship('Post', backref='article_views')

    def __repr__(self):
        return f'<ArticleView {self.ip} on {self.post_id} at {self.date}>'

class Share(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    network = db.Column(db.String(20), nullable=False)  # facebook, twitter, linkedin, whatsapp
    date = db.Column(db.Date, default=lambda: datetime.utcnow().date())

    post = db.relationship('Post', backref='shares')

    def __repr__(self):
        return f'<Share {self.network} on {self.post_id} at {self.date}>'

# Table d'association pour les tags
post_tags = db.Table('post_tags',
    db.Column('post_id', db.Integer, db.ForeignKey('post.id'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tag.id'), primary_key=True)
)

class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    slug = db.Column(db.String(50), unique=True, nullable=False)

    posts = db.relationship('Post', secondary=post_tags, backref=db.backref('tags', lazy='dynamic'))

    def __repr__(self):
        return f'<Tag {self.name}>'

class Person(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    bio = db.Column(db.Text, nullable=True)
    photo = db.Column(db.String(500), nullable=True)
    date_naissance = db.Column(db.Date, nullable=True)
    nationalite = db.Column(db.String(100), nullable=True)
    profession = db.Column(db.String(100), nullable=True)

    def __repr__(self):
        return f'<Person {self.prenom} {self.nom}>'

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    type = db.Column(db.String(50), nullable=False)  # 'comment', 'like', 'share', etc.
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    related_post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=True)

    user = db.relationship('User', backref='notifications')
    post = db.relationship('Post', backref='notifications')

    def __repr__(self):
        return f'<Notification {self.type} for {self.user_id}>'

class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='favorites')
    post = db.relationship('Post', backref='favorites')

    def __repr__(self):
        return f'<Favorite user:{self.user_id} post:{self.post_id}>'