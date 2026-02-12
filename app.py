from flask import Flask, render_template, request, redirect, url_for, flash, abort, make_response, jsonify, json, session
from models import db, Post, User, Comment, View, Person, Visit, Like, ArticleView, Share, Tag, Notification, Favorite
import os
from slugify import slugify
from datetime import datetime, timedelta, date, timezone
from flask_login import LoginManager, login_required, logout_user, current_user, login_user
from werkzeug.utils import secure_filename
from PIL import Image
from dotenv import load_dotenv
from flask_caching import Cache
from flask_socketio import SocketIO, emit, join_room, leave_room
from functools import wraps

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('SQLALCHEMY_DATABASE_URI') or 'sqlite:///magazine.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.environ.get('UPLOAD_FOLDER') or 'static/uploads'
allowed_ext = os.environ.get('ALLOWED_EXTENSIONS') or 'png,jpg,jpeg,gif,webp'
app.config['ALLOWED_EXTENSIONS'] = set(allowed_ext.split(','))

# Configuration des sessions persistantes
app.config['SESSION_PERMANENT'] = True  # Sessions permanentes
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)  # Durée de vie de 7 jours
app.config['SESSION_COOKIE_SECURE'] = False  # False pour développement (True en production avec HTTPS)
app.config['SESSION_COOKIE_HTTPONLY'] = True  # Sécurité: cookie inaccessible via JavaScript
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # Protection CSRF

# Configuration du cache
app.config['CACHE_TYPE'] = 'simple'  # Cache en mémoire pour développement
app.config['CACHE_DEFAULT_TIMEOUT'] = 300  # 5 minutes
cache = Cache(app)

# Configuration SocketIO pour les notifications temps réel
socketio = SocketIO(app, cors_allowed_origins="*")

# Configuration Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Décorateur pour vérifier les droits admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)  # Forbidden
        return f(*args, **kwargs)
    return decorated_function

def allowed_file(filename):
    if not filename:
        print("No filename")
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    allowed = ext in app.config['ALLOWED_EXTENSIONS']
    print(f"Extension: {ext}, Allowed: {allowed}")
    return allowed

def upload_file(file):
    if file and allowed_file(file.filename):
        print(f"Uploading file: {file.filename}")
        filename = secure_filename(file.filename)
        name, ext = os.path.splitext(filename)
        if ext.lower() == '.webp':
            # Already WebP, save directly
            webp_filename = filename
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], webp_filename)
            file.save(file_path)
            print(f"Saved WebP directly: {webp_filename}")
            return 'uploads/' + webp_filename
        else:
            webp_filename = name + '.webp'
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            print(f"Saved to: {file_path}")
            # Convert to WebP
            try:
                with Image.open(file_path) as img:
                    img.convert('RGB').save(os.path.join(app.config['UPLOAD_FOLDER'], webp_filename), 'WEBP', quality=85)
                # Remove original file
                os.remove(file_path)
                print(f"Converted to WebP: {webp_filename}")
                return 'uploads/' + webp_filename
            except Exception as e:
                print(f"Error converting image: {e}")
                return None
    else:
        print(f"File not allowed or no file: {file}")
    return None

db.init_app(app)

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', is_admin=True)
        admin.set_password('password')
        db.session.add(admin)
        db.session.commit()
    else:
        # S'assurer que l'utilisateur admin existant a bien les droits admin
        admin_user = User.query.filter_by(username='admin').first()
        if not admin_user.is_admin:
            admin_user.is_admin = True
            db.session.commit()

@app.before_request
def count_view():
    if request.endpoint in ['index', 'article', 'search', 'about', 'contact']:
        today = datetime.now(timezone.utc).date()
        ip = request.remote_addr
        # Vérifier si cette IP a déjà visité aujourd'hui
        existing_visit = Visit.query.filter_by(ip=ip, date=today).first()
        if not existing_visit:
            visit = Visit(ip=ip, date=today)
            db.session.add(visit)
        # Incrémenter le compteur total des vues
        view = View.query.filter_by(date=today).first()
        if view:
            view.count += 1
        else:
            view = View(date=today, count=1)
            db.session.add(view)
        
        # Tracking par article si c'est une page article
        if request.endpoint == 'article':
            slug = request.view_args.get('slug')
            if slug:
                post = Post.query.filter_by(slug=slug).first()
                if post:
                    # Vérifier si cette IP a déjà vu cet article aujourd'hui
                    existing_article_view = ArticleView.query.filter_by(post_id=post.id, ip=ip, date=today).first()
                    if not existing_article_view:
                        article_view = ArticleView(post_id=post.id, ip=ip, date=today)
                        db.session.add(article_view)
        
        db.session.commit()

@app.route('/')
def index():
    page = request.args.get('page', 1, type=int)
    pagination = Post.query.order_by(Post.date_publication.desc()).paginate(page=page, per_page=10, error_out=False)
    posts = pagination.items
    hero_post = posts[0] if posts else None
    other_posts = posts[1:] if len(posts) > 1 else []

    # Debug: vérifier l'état de la session
    print(f"Session: {session}")
    print(f"Current user authenticated: {current_user.is_authenticated}")
    if current_user.is_authenticated:
        print(f"Current user: {current_user.username}, ID: {current_user.id}")

    return render_template('index.html', hero_post=hero_post, other_posts=other_posts, pagination=pagination)

@app.route('/article/<slug>', methods=['GET', 'POST'])
def article(slug):
    post = db.session.query(Post).filter_by(slug=slug).first()
    if not post:
        abort(404)
    if request.method == 'POST':
        auteur_nom = request.form.get('auteur_nom')
        contenu = request.form.get('contenu')
        parent_id = request.form.get('parent_id', type=int)
        if auteur_nom and contenu:
            comment = Comment(auteur_nom=auteur_nom, contenu=contenu, post_id=post.id, parent_id=parent_id)
            db.session.add(comment)

            # Créer une notification pour l'auteur de l'article s'il existe
            if post.auteur:
                send_notification(
                    user_id=post.auteur.id,
                    notification_type='comment',
                    message=f"Nouveau commentaire sur votre article '{post.titre}' par {auteur_nom}",
                    data={'post_id': post.id, 'post_slug': post.slug, 'comment_id': comment.id}
                )

            # Si c'est une réponse à un commentaire, notifier l'auteur du commentaire parent
            if parent_id:
                parent_comment = Comment.query.get(parent_id)
                if parent_comment and parent_comment.user_id:  # Si le commentaire parent a un user_id
                    send_notification(
                        user_id=parent_comment.user_id,
                        notification_type='reply',
                        message=f"{auteur_nom} a répondu à votre commentaire sur '{post.titre}'",
                        data={'post_id': post.id, 'post_slug': post.slug, 'comment_id': comment.id, 'parent_comment_id': parent_id}
                    )

            db.session.commit()

            # Émettre un événement temps réel pour mettre à jour les commentaires
            socketio.emit('new_comment', {
                'post_id': post.id,
                'comment': {
                    'id': comment.id,
                    'auteur_nom': comment.auteur_nom,
                    'contenu': comment.contenu,
                    'parent_id': comment.parent_id,
                    'date_publication': comment.date_publication.isoformat()
                }
            }, room=f'article_{post.id}')

            flash('Commentaire ajouté avec succès.')
        else:
            flash('Veuillez remplir tous les champs.')
        return redirect(url_for('article', slug=slug))
    comments = Comment.query.filter_by(post_id=post.id, is_approved=True).order_by(Comment.date_publication.asc()).all()
    likes = Like.query.filter_by(post_id=post.id, type='like').count()
    dislikes = Like.query.filter_by(post_id=post.id, type='dislike').count()
    return render_template('article.html', post=post, comments=comments, likes=likes, dislikes=dislikes)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    categorie = request.args.get('categorie', '')
    auteur = request.args.get('auteur', '')
    tag = request.args.get('tag', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    period = request.args.get('period', '')  # 'week', 'month', 'year'
    min_likes = request.args.get('min_likes', type=int)
    min_comments = request.args.get('min_comments', type=int)
    sort_by = request.args.get('sort', 'relevance')  # 'relevance', 'date', 'popularity', 'comments'
    search_comments = request.args.get('search_comments', 'false').lower() == 'true'

    posts_query = Post.query

    # Recherche textuelle
    if query:
        search_filters = [
            Post.titre.contains(query),
            Post.contenu.contains(query),
            Post.description.contains(query),
            Post.keywords.contains(query)
        ]

        # Recherche dans les commentaires si demandé
        if search_comments:
            posts_query = posts_query.join(Comment).filter(
                db.and_(
                    Comment.contenu.contains(query),
                    Comment.is_approved == True
                )
            ).distinct()
        else:
            posts_query = posts_query.filter(db.or_(*search_filters))

    # Filtres de base
    if categorie:
        posts_query = posts_query.filter(Post.categorie.contains(categorie))

    if auteur:
        posts_query = posts_query.join(User).filter(
            db.or_(
                User.nom.contains(auteur),
                User.prenom.contains(auteur),
                User.username.contains(auteur)
            )
        )

    if tag:
        posts_query = posts_query.join(Post.tags).filter(Tag.name.contains(tag))

    # Filtre par période
    if period:
        now = datetime.now(timezone.utc)
        if period == 'week':
            start_date = now - timedelta(days=7)
        elif period == 'month':
            start_date = now - timedelta(days=30)
        elif period == 'year':
            start_date = now - timedelta(days=365)
        else:
            start_date = None

        if start_date:
            posts_query = posts_query.filter(Post.date_publication >= start_date)

    # Filtres de dates personnalisés
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d')
            posts_query = posts_query.filter(Post.date_publication >= date_from_obj)
        except ValueError:
            pass

    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d')
            posts_query = posts_query.filter(Post.date_publication <= date_to_obj)
        except ValueError:
            pass

    # Filtres de popularité
    if min_likes or min_comments:
        # On doit faire une sous-requête pour compter les likes et commentaires
        from sqlalchemy import func

        subquery_likes = db.session.query(
            Like.post_id,
            func.count(Like.id).label('like_count')
        ).filter(Like.type == 'like').group_by(Like.post_id).subquery()

        subquery_comments = db.session.query(
            Comment.post_id,
            func.count(Comment.id).label('comment_count')
        ).filter(Comment.is_approved == True).group_by(Comment.post_id).subquery()

        posts_query = posts_query.outerjoin(subquery_likes, Post.id == subquery_likes.c.post_id)\
                                .outerjoin(subquery_comments, Post.id == subquery_comments.c.post_id)

        if min_likes:
            posts_query = posts_query.filter(db.or_(
                subquery_likes.c.like_count >= min_likes,
                subquery_likes.c.like_count.is_(None)  # Pour gérer les articles sans likes
            ))

        if min_comments:
            posts_query = posts_query.filter(db.or_(
                subquery_comments.c.comment_count >= min_comments,
                subquery_comments.c.comment_count.is_(None)
            ))

    # Tri
    if sort_by == 'date':
        posts_query = posts_query.order_by(Post.date_publication.desc())
    elif sort_by == 'popularity':
        # Tri par nombre de likes (nécessite une jointure)
        subquery_popularity = db.session.query(
            Like.post_id,
            func.count(Like.id).label('popularity')
        ).filter(Like.type == 'like').group_by(Like.post_id).subquery()

        posts_query = posts_query.outerjoin(subquery_popularity, Post.id == subquery_popularity.c.post_id)\
                                .order_by(db.desc(db.coalesce(subquery_popularity.c.popularity, 0)))
    elif sort_by == 'comments':
        # Tri par nombre de commentaires
        subquery_comment_count = db.session.query(
            Comment.post_id,
            func.count(Comment.id).label('comment_count')
        ).filter(Comment.is_approved == True).group_by(Comment.post_id).subquery()

        posts_query = posts_query.outerjoin(subquery_comment_count, Post.id == subquery_comment_count.c.post_id)\
                                .order_by(db.desc(db.coalesce(subquery_comment_count.c.comment_count, 0)))
    else:  # relevance (par défaut)
        posts_query = posts_query.order_by(Post.date_publication.desc())

    posts = posts_query.all()

    return render_template('search.html', posts=posts, query=query, categorie=categorie,
                         auteur=auteur, tag=tag, date_from=date_from, date_to=date_to,
                         period=period, min_likes=min_likes, min_comments=min_comments,
                         sort_by=sort_by, search_comments=search_comments)

@app.route('/category/<name>')
def category(name):
    """Affiche les articles d'une catégorie spécifique de manière simple"""
    page = request.args.get('page', 1, type=int)
    per_page = 12

    # Récupérer les articles de la catégorie
    posts_query = Post.query.filter_by(categorie=name).order_by(Post.date_publication.desc())
    posts_paginated = posts_query.paginate(page=page, per_page=per_page, error_out=False)

    return render_template('category.html', 
                         posts=posts_paginated, 
                         category_name=name,
                         title=f"{name} - Enjoy média")

@app.route('/search/export')
@login_required
def export_search():
    """Export des résultats de recherche au format CSV"""
    query = request.args.get('q', '')
    categorie = request.args.get('categorie', '')
    auteur = request.args.get('auteur', '')
    tag = request.args.get('tag', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    period = request.args.get('period', '')
    min_likes = request.args.get('min_likes', type=int)
    min_comments = request.args.get('min_comments', type=int)
    sort_by = request.args.get('sort', 'relevance')
    search_comments = request.args.get('search_comments', 'false').lower() == 'true'
    format_type = request.args.get('format', 'csv')  # 'csv' ou 'json'

    # Même logique que la recherche
    posts_query = Post.query

    if query:
        search_filters = [
            Post.titre.contains(query),
            Post.contenu.contains(query),
            Post.description.contains(query),
            Post.keywords.contains(query)
        ]

        if search_comments:
            posts_query = posts_query.join(Comment).filter(
                db.and_(
                    Comment.contenu.contains(query),
                    Comment.is_approved == True
                )
            ).distinct()
        else:
            posts_query = posts_query.filter(db.or_(*search_filters))

    if categorie:
        posts_query = posts_query.filter(Post.categorie.contains(categorie))

    if auteur:
        posts_query = posts_query.join(User).filter(
            db.or_(
                User.nom.contains(auteur),
                User.prenom.contains(auteur),
                User.username.contains(auteur)
            )
        )

    if tag:
        posts_query = posts_query.join(Post.tags).filter(Tag.name.contains(tag))

    if period:
        now = datetime.now(timezone.utc)
        if period == 'week':
            start_date = now - timedelta(days=7)
        elif period == 'month':
            start_date = now - timedelta(days=30)
        elif period == 'year':
            start_date = now - timedelta(days=365)

        if start_date:
            posts_query = posts_query.filter(Post.date_publication >= start_date)

    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d')
            posts_query = posts_query.filter(Post.date_publication >= date_from_obj)
        except ValueError:
            pass

    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d')
            posts_query = posts_query.filter(Post.date_publication <= date_to_obj)
        except ValueError:
            pass

    posts = posts_query.order_by(Post.date_publication.desc()).all()

    if format_type == 'json':
        # Export JSON
        data = []
        for post in posts:
            likes = len([l for l in post.likes if l.type == 'like'])
            dislikes = len([l for l in post.likes if l.type == 'dislike'])
            comments_count = len([c for c in post.comments if c.is_approved])

            data.append({
                'id': post.id,
                'titre': post.titre,
                'slug': post.slug,
                'categorie': post.categorie,
                'description': post.description,
                'keywords': post.keywords,
                'auteur': f"{post.auteur.prenom} {post.auteur.nom}" if post.auteur.prenom or post.auteur.nom else post.auteur.username,
                'date_publication': post.date_publication.isoformat(),
                'likes': likes,
                'dislikes': dislikes,
                'comments': comments_count,
                'tags': [tag.name for tag in post.tags],
                'url': url_for('article', slug=post.slug, _external=True)
            })

        response = make_response(jsonify(data))
        response.headers['Content-Disposition'] = 'attachment; filename=search_results.json'
        response.headers['Content-Type'] = 'application/json'
        return response

    else:
        # Export CSV
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)

        # En-têtes
        writer.writerow([
            'ID', 'Titre', 'Catégorie', 'Auteur', 'Date publication',
            'Description', 'Mots-clés', 'Likes', 'Dislikes', 'Commentaires', 'Tags', 'URL'
        ])

        # Données
        for post in posts:
            likes = len([l for l in post.likes if l.type == 'like'])
            dislikes = len([l for l in post.likes if l.type == 'dislike'])
            comments_count = len([c for c in post.comments if c.is_approved])
            tags_str = ', '.join([tag.name for tag in post.tags])

            writer.writerow([
                post.id,
                post.titre,
                post.categorie,
                f"{post.auteur.prenom} {post.auteur.nom}" if post.auteur.prenom or post.auteur.nom else post.auteur.username,
                post.date_publication.strftime('%Y-%m-%d %H:%M:%S'),
                post.description or '',
                post.keywords or '',
                likes,
                dislikes,
                comments_count,
                tags_str,
                url_for('article', slug=post.slug, _external=True)
            ])

        # Créer la réponse
        output.seek(0)
        response = make_response(output.getvalue())
        response.headers['Content-Disposition'] = 'attachment; filename=search_results.csv'
        response.headers['Content-Type'] = 'text/csv; charset=utf-8'
        return response

@app.route('/api/search-suggestions')
def search_suggestions():
    """API pour les suggestions de recherche en temps réel"""
    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify([])

    suggestions = []

    # Suggestions de titres d'articles
    titles = Post.query.filter(Post.titre.contains(query)).limit(5).all()
    for post in titles:
        suggestions.append({
            'text': post.titre,
            'type': '📄 Article'
        })

    # Suggestions d'auteurs
    authors = db.session.query(User).filter(
        db.or_(
            User.nom.contains(query),
            User.prenom.contains(query),
            User.username.contains(query)
        )
    ).limit(3).all()
    for author in authors:
        name = f"{author.prenom} {author.nom}".strip() or author.username
        suggestions.append({
            'text': name,
            'type': '👤 Auteur'
        })

    # Suggestions de tags
    tags = Tag.query.filter(Tag.name.contains(query)).limit(3).all()
    for tag in tags:
        suggestions.append({
            'text': tag.name,
            'type': '🏷️ Tag'
        })

    # Suggestions de catégories
    categories = db.session.query(Post.categorie).filter(Post.categorie.contains(query)).distinct().limit(2).all()
    for cat in categories:
        suggestions.append({
            'text': cat[0],
            'type': '📂 Catégorie'
        })

    # Éliminer les doublons
    seen = set()
    unique_suggestions = []
    for suggestion in suggestions:
        if suggestion['text'] not in seen:
            seen.add(suggestion['text'])
            unique_suggestions.append(suggestion)

    return jsonify(unique_suggestions[:8])  # Maximum 8 suggestions

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.route('/people')
@cache.cached(timeout=600)  # Cache 10 minutes
def people():
    persons = Person.query.order_by(Person.nom).all()
    return render_template('people.html', persons=persons)

@app.route('/person/<slug>')
@cache.cached(timeout=600)  # Cache 10 minutes
def person(slug):
    person = Person.query.filter_by(slug=slug).first()
    if not person:
        abort(404)
    return render_template('person.html', person=person)

@app.route('/tags')
@cache.cached(timeout=600)  # Cache 10 minutes
def tags():
    tags = Tag.query.order_by(Tag.name).all()
    return render_template('tags.html', tags=tags)

@app.route('/tag/<slug>')
@cache.cached(timeout=600)  # Cache 10 minutes
def tag(slug):
    tag = Tag.query.filter_by(slug=slug).first()
    if not tag:
        abort(404)
    posts = tag.posts.order_by(Post.date_publication.desc()).all()
    return render_template('tag.html', tag=tag, posts=posts)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=True)  # Se souvenir de l'utilisateur
            session.permanent = True  # Marquer la session comme permanente
            # Rediriger vers admin si c'est un admin, sinon vers l'accueil
            if user.is_admin:
                return redirect(url_for('admin'))
            else:
                return redirect(url_for('index'))
        else:
            flash('Identifiants invalides')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        # Validation
        if password != confirm_password:
            flash('Les mots de passe ne correspondent pas')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('Le mot de passe doit contenir au moins 6 caractères')
            return render_template('register.html')
        
        # Vérifier si l'utilisateur existe déjà
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('Ce nom d\'utilisateur est déjà pris')
            return render_template('register.html')
        
        # Créer le nouvel utilisateur (pas admin par défaut)
        user = User(username=username, is_admin=False)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        login_user(user, remember=True)  # Se souvenir du nouvel utilisateur
        session.permanent = True  # Marquer la session comme permanente
        flash('Compte créé avec succès !')
        return redirect(url_for('index'))
    
    return render_template('register.html')

@app.route('/admin/users')
@admin_required
def manage_users():
    users = User.query.all()
    return render_template('users.html', users=users)

@app.route('/admin/users/add', methods=['GET', 'POST'])
@admin_required
def add_user():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        nom = request.form.get('nom')
        prenom = request.form.get('prenom')
        bio = request.form.get('bio')
        instagram = request.form.get('instagram')
        twitter = request.form.get('twitter')
        facebook = request.form.get('facebook')
        linkedin = request.form.get('linkedin')
        photo_profil = upload_file(request.files.get('photo_file'))
        is_admin = request.form.get('is_admin') == 'on'
        user = User(username=username, nom=nom, prenom=prenom, bio=bio, instagram=instagram, twitter=twitter, facebook=facebook, linkedin=linkedin, photo_profil=photo_profil, is_admin=is_admin)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('manage_users'))
    return render_template('add_user.html')

@app.route('/admin/users/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def edit_user(id):
    user = db.session.get(User, id)
    if not user:
        abort(404)
    if request.method == 'POST':
        user.username = request.form['username']
        user.nom = request.form.get('nom')
        user.prenom = request.form.get('prenom')
        user.bio = request.form.get('bio')
        user.instagram = request.form.get('instagram')
        user.twitter = request.form.get('twitter')
        user.facebook = request.form.get('facebook')
        user.linkedin = request.form.get('linkedin')
        uploaded_photo = upload_file(request.files.get('photo_file'))
        if uploaded_photo:
            user.photo_profil = uploaded_photo
        user.is_admin = request.form.get('is_admin') == 'on'
        if request.form['password']:
            user.set_password(request.form['password'])
        db.session.commit()
        return redirect(url_for('manage_users'))
    return render_template('edit_user.html', user=user)

@app.route('/admin/users/delete/<int:id>')
@admin_required
def delete_user(id):
    user = db.session.get(User, id)
    if not user:
        abort(404)
    if user.username != 'admin':  # Prevent deleting main admin
        db.session.delete(user)
        db.session.commit()
    return redirect(url_for('manage_users'))

@app.route('/admin/comments')
@admin_required
def manage_comments():
    comments = Comment.query.order_by(Comment.date_publication.desc()).all()
    return render_template('comments.html', comments=comments)

@app.route('/admin/comments/approve/<int:id>')
@admin_required
def approve_comment(id):
    comment = db.session.get(Comment, id)
    if not comment:
        abort(404)
    comment.is_approved = True
    db.session.commit()
    flash('Commentaire approuvé.')
    return redirect(url_for('manage_comments'))

@app.route('/admin/comments/reject/<int:id>')
@admin_required
def reject_comment(id):
    comment = db.session.get(Comment, id)
    if not comment:
        abort(404)
    comment.is_approved = False
    db.session.commit()
    flash('Commentaire rejeté.')
    return redirect(url_for('manage_comments'))

@app.route('/admin/notifications')
@admin_required
def manage_notifications():
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    return render_template('notifications.html', notifications=notifications)

@app.route('/admin/notifications/mark-read/<int:id>')
@admin_required
def mark_notification_read(id):
    notification = db.session.get(Notification, id)
    if notification and notification.user_id == current_user.id:
        notification.is_read = True
        db.session.commit()
    return redirect(url_for('manage_notifications'))

@app.route('/admin/notifications/delete/<int:id>')
@admin_required
def delete_notification(id):
    notification = db.session.get(Notification, id)
    if notification and notification.user_id == current_user.id:
        db.session.delete(notification)
        db.session.commit()
    return redirect(url_for('manage_notifications'))

@app.route('/admin/people')
@admin_required
def manage_people():
    persons = Person.query.all()
    return render_template('people_admin.html', persons=persons)

@app.route('/admin/people/add', methods=['GET', 'POST'])
@admin_required
def add_person():
    if request.method == 'POST':
        nom = request.form['nom']
        prenom = request.form['prenom']
        bio = request.form.get('bio')
        date_naissance_str = request.form.get('date_naissance')
        date_naissance = date.fromisoformat(date_naissance_str) if date_naissance_str else None
        nationalite = request.form.get('nationalite')
        profession = request.form.get('profession')
        photo = upload_file(request.files.get('photo_file'))
        slug = slugify(f"{prenom} {nom}")
        person = Person(nom=nom, prenom=prenom, slug=slug, bio=bio, photo=photo, date_naissance=date_naissance, nationalite=nationalite, profession=profession)
        db.session.add(person)
        db.session.commit()
        return redirect(url_for('manage_people'))
    return render_template('add_person.html')

@app.route('/admin/people/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def edit_person(id):
    person = db.session.get(Person, id)
    if not person:
        abort(404)
    if request.method == 'POST':
        person.nom = request.form['nom']
        person.prenom = request.form['prenom']
        person.bio = request.form.get('bio')
        date_naissance_str = request.form.get('date_naissance')
        person.date_naissance = date.fromisoformat(date_naissance_str) if date_naissance_str else None
        person.nationalite = request.form.get('nationalite')
        person.profession = request.form.get('profession')
        uploaded_photo = upload_file(request.files.get('photo_file'))
        if uploaded_photo:
            person.photo = uploaded_photo
        person.slug = slugify(f"{person.prenom} {person.nom}")
        db.session.commit()
        return redirect(url_for('manage_people'))
    return render_template('edit_person.html', person=person)

@app.route('/admin/people/delete/<int:id>')
@admin_required
def delete_person(id):
    person = db.session.get(Person, id)
    if not person:
        abort(404)
    db.session.delete(person)
    db.session.commit()
    return redirect(url_for('manage_people'))

@app.route('/admin/stats')
@admin_required
def stats():
    total_posts = Post.query.count()
    posts_today = Post.query.filter(db.func.date(Post.date_publication) == datetime.utcnow().date()).count()
    total_views = db.session.query(db.func.sum(View.count)).scalar() or 0
    views_today = View.query.filter_by(date=datetime.utcnow().date()).first()
    views_today_count = views_today.count if views_today else 0
    total_comments = Comment.query.count()
    total_likes = Like.query.filter_by(type='like').count()
    total_dislikes = Like.query.filter_by(type='dislike').count()
    total_unique_visits = db.session.query(db.func.count(db.func.distinct(Visit.ip))).scalar()
    unique_visits_today = db.session.query(db.func.count(db.func.distinct(Visit.ip))).filter(Visit.date == datetime.now(timezone.utc).date()).scalar()

    # Données pour les 30 derniers jours
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=29)

    # Articles par jour
    posts_data = db.session.query(
        db.func.date(Post.date_publication).label('date'),
        db.func.count(Post.id).label('count')
    ).filter(Post.date_publication >= start_date).group_by(db.func.date(Post.date_publication)).all()
    posts_dict = {str(d.date): d.count for d in posts_data}

    # Vues par jour
    views_data = View.query.filter(View.date >= start_date).all()
    views_dict = {str(v.date): v.count for v in views_data}

    # Visites uniques par jour
    unique_visits_data = db.session.query(
        Visit.date,
        db.func.count(db.func.distinct(Visit.ip)).label('count')
    ).filter(Visit.date >= start_date).group_by(Visit.date).all()
    unique_visits_dict = {str(d.date): d.count for d in unique_visits_data}

    # Commentaires par jour
    comments_data = db.session.query(
        db.func.date(Comment.date_publication).label('date'),
        db.func.count(Comment.id).label('count')
    ).filter(Comment.date_publication >= start_date).group_by(db.func.date(Comment.date_publication)).all()
    comments_dict = {str(d.date): d.count for d in comments_data}

    # Générer les labels et données pour 30 jours
    dates = [(start_date + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(30)]
    posts_chart = [posts_dict.get(date, 0) for date in dates]
    views_chart = [views_dict.get(date, 0) for date in dates]
    unique_visits_chart = [unique_visits_dict.get(date, 0) for date in dates]
    comments_chart = [comments_dict.get(date, 0) for date in dates]

    return render_template('stats.html', 
                           total_posts=total_posts, posts_today=posts_today, 
                           total_views=total_views, views_today=views_today_count, 
                           total_comments=total_comments,
                           total_likes=total_likes, total_dislikes=total_dislikes,
                           total_unique_visits=total_unique_visits, unique_visits_today=unique_visits_today,
                           dates=dates, posts_chart=posts_chart, 
                           views_chart=views_chart, unique_visits_chart=unique_visits_chart, comments_chart=comments_chart)

@app.route('/admin/stats/articles')
@admin_required
def stats_articles():
    page = request.args.get('page', 1, type=int)
    per_page = 10
    sort = request.args.get('sort', 'date')
    order = request.args.get('order', 'desc')
    
    query = Post.query
    
    # Tri
    if sort == 'title':
        if order == 'asc':
            query = query.order_by(Post.titre.asc())
        else:
            query = query.order_by(Post.titre.desc())
    elif sort == 'date':
        if order == 'asc':
            query = query.order_by(Post.date_publication.asc())
        else:
            query = query.order_by(Post.date_publication.desc())
    # Pour les autres, on triera après récupération
    
    posts = query.paginate(page=page, per_page=per_page, error_out=False)
    
    # Calculer les stats pour chaque post
    posts_with_stats = []
    for post in posts.items:
        likes = Like.query.filter_by(post_id=post.id, type='like').count()
        dislikes = Like.query.filter_by(post_id=post.id, type='dislike').count()
        comments_count = Comment.query.filter_by(post_id=post.id).count()
        # Vues uniques par article
        unique_views = db.session.query(db.func.count(db.func.distinct(ArticleView.ip))).filter(ArticleView.post_id == post.id).scalar()
        # Partages totaux
        shares = Share.query.filter_by(post_id=post.id).count()
        posts_with_stats.append({
            'post': post,
            'unique_views': unique_views,
            'likes': likes,
            'dislikes': dislikes,
            'comments': comments_count,
            'shares': shares
        })
    
    # Si tri par likes, dislikes, etc., trier la liste
    if sort in ['likes', 'dislikes', 'comments', 'shares', 'unique_views']:
        reverse = order == 'desc'
        posts_with_stats.sort(key=lambda x: x[sort], reverse=reverse)
    
    return render_template('stats_articles.html', posts_with_stats=posts_with_stats, posts=posts, sort=sort, order=order)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/admin', methods=['GET', 'POST'])
@admin_required
def admin():
    if request.method == 'POST':
        titre = request.form['titre']
        contenu = request.form['contenu']
        image_url = upload_file(request.files.get('image_file'))
        if not image_url and request.files.get('image_file'):
            flash("Erreur lors de l'upload de l'image. Vérifiez le format (PNG, JPG, JPEG, GIF).")
        print(f"Image URL: {image_url}")
        categorie = request.form['categorie']
        description = request.form.get('description', '')
        keywords = request.form.get('keywords', '')
        slug = slugify(titre)
        new_post = Post(titre=titre, slug=slug, contenu=contenu, image_url=image_url, categorie=categorie, description=description, keywords=keywords, auteur_id=current_user.id)
        people_ids = request.form.getlist('people')
        new_people_str = request.form.get('new_people', '')
        all_people = []
        if people_ids:
            all_people.extend(Person.query.filter(Person.id.in_(people_ids)).all())
        if new_people_str:
            new_names = [name.strip() for name in new_people_str.split(',') if name.strip()]
            for name in new_names:
                parts = name.split(' ', 1)
                prenom = parts[0] if len(parts) > 0 else ''
                nom = parts[1] if len(parts) > 1 else ''
                existing = Person.query.filter_by(prenom=prenom, nom=nom).first()
                if not existing:
                    existing = Person(prenom=prenom, nom=nom, slug=slugify(f"{prenom} {nom}"))
                    db.session.add(existing)
                if existing not in all_people:
                    all_people.append(existing)
        new_post.people.extend(all_people)
        
        # Gestion des tags
        tags_str = request.form.get('tags', '')
        if tags_str:
            tag_names = [name.strip().lower() for name in tags_str.split(',') if name.strip()]
            for tag_name in tag_names:
                tag = Tag.query.filter_by(name=tag_name).first()
                if not tag:
                    tag = Tag(name=tag_name, slug=slugify(tag_name))
                    db.session.add(tag)
                if tag not in new_post.tags:
                    new_post.tags.append(tag)
        
        db.session.add(new_post)
        db.session.commit()
        return redirect(url_for('admin'))
    posts = Post.query.all()
    persons = Person.query.all()
    return render_template('admin.html', posts=posts, datetime_now=datetime.now(), persons=persons)

@app.route('/admin/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def edit_post(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)
    if request.method == 'POST':
        post.titre = request.form['titre']
        post.contenu = request.form['contenu']
        uploaded_image = upload_file(request.files.get('image_file'))
        if uploaded_image:
            post.image_url = uploaded_image
        elif request.files.get('image_file'):
            flash("Erreur lors de l'upload de l'image. Vérifiez le format (PNG, JPG, JPEG, GIF).")
        post.categorie = request.form['categorie']
        post.description = request.form.get('description', '')
        post.keywords = request.form.get('keywords', '')
        post.slug = slugify(post.titre)
        people_ids = request.form.getlist('people')
        new_people_str = request.form.get('new_people', '')
        all_people = []
        if people_ids:
            all_people.extend(Person.query.filter(Person.id.in_(people_ids)).all())
        if new_people_str:
            new_names = [name.strip() for name in new_people_str.split(',') if name.strip()]
            for name in new_names:
                parts = name.split(' ', 1)
                prenom = parts[0] if len(parts) > 0 else ''
                nom = parts[1] if len(parts) > 1 else ''
                existing = Person.query.filter_by(prenom=prenom, nom=nom).first()
                if not existing:
                    existing = Person(prenom=prenom, nom=nom, slug=slugify(f"{prenom} {nom}"))
                    db.session.add(existing)
                if existing not in all_people:
                    all_people.append(existing)
        post.people = all_people
        
        # Gestion des tags
        tags_str = request.form.get('tags', '')
        post.tags = []
        if tags_str:
            tag_names = [name.strip().lower() for name in tags_str.split(',') if name.strip()]
            for tag_name in tag_names:
                tag = Tag.query.filter_by(name=tag_name).first()
                if not tag:
                    tag = Tag(name=tag_name, slug=slugify(tag_name))
                    db.session.add(tag)
                post.tags.append(tag)
        
        db.session.commit()
        return redirect(url_for('admin'))
    return render_template('admin.html', post=post, posts=Post.query.all(), persons=Person.query.all())

@app.route('/admin/delete/<int:id>')
@admin_required
def delete_post(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)
    db.session.delete(post)
    db.session.commit()
    return redirect(url_for('admin'))

@app.route('/sitemap.xml')
def sitemap():
    posts = Post.query.all()
    urls = []
    # Page d'accueil
    urls.append({
        'loc': url_for('index', _external=True),
        'lastmod': datetime.now().strftime('%Y-%m-%d'),
        'changefreq': 'weekly',
        'priority': '1.0'
    })
    # Articles
    for post in posts:
        urls.append({
            'loc': url_for('article', slug=post.slug, _external=True),
            'lastmod': post.date_publication.strftime('%Y-%m-%d'),
            'changefreq': 'monthly',
            'priority': '0.8'
        })
    # Générer XML
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url in urls:
        xml += '  <url>\n'
        xml += f'    <loc>{url["loc"]}</loc>\n'
        xml += f'    <lastmod>{url["lastmod"]}</lastmod>\n'
        xml += f'    <changefreq>{url["changefreq"]}</changefreq>\n'
        xml += f'    <priority>{url["priority"]}</priority>\n'
        xml += '  </url>\n'
    xml += '</urlset>'
    response = make_response(xml)
    response.headers['Content-Type'] = 'application/xml'
    return response

@app.route('/vote/<int:post_id>/<action>', methods=['POST'])
def vote(post_id, action):
    if action not in ['like', 'dislike']:
        return jsonify({'error': 'Invalid action'}), 400
    
    post = Post.query.get_or_404(post_id)
    user_id = current_user.id if current_user.is_authenticated else None
    
    # Check if user already voted
    existing = Like.query.filter_by(post_id=post_id, user_id=user_id).first()
    if existing:
        if existing.type == action:
            # Remove vote
            db.session.delete(existing)
        else:
            # Change vote
            existing.type = action
    else:
        like = Like(user_id=user_id, post_id=post_id, type=action)
        db.session.add(like)
    
    db.session.commit()
    
    # Envoyer une notification à l'auteur de l'article pour les nouveaux likes
    if not existing and post.auteur and user_id != post.auteur.id:
        send_notification(
            user_id=post.auteur.id,
            notification_type='like',
            message=f"Quelqu'un a aimé votre article '{post.titre}'",
            data={'post_id': post.id, 'post_slug': post.slug}
        )
    
    # Count likes and dislikes
    likes = Like.query.filter_by(post_id=post_id, type='like').count()
    dislikes = Like.query.filter_by(post_id=post_id, type='dislike').count()
    
    return jsonify({'likes': likes, 'dislikes': dislikes})

@app.route('/share/<int:post_id>/<network>', methods=['POST'])
def share(post_id, network):
    if network not in ['facebook', 'twitter', 'linkedin', 'whatsapp']:
        return jsonify({'error': 'Invalid network'}), 400
    
    post = Post.query.get_or_404(post_id)
    today = datetime.utcnow().date()
    
    share = Share(post_id=post_id, network=network, date=today)
    db.session.add(share)
    db.session.commit()
    
    return jsonify({'success': True})

# Routes pour les favoris
@app.route('/favorite/<int:post_id>', methods=['POST'])
@login_required
def toggle_favorite(post_id):
    post = Post.query.get_or_404(post_id)
    favorite = Favorite.query.filter_by(user_id=current_user.id, post_id=post_id).first()
    
    if favorite:
        # Retirer des favoris
        db.session.delete(favorite)
        db.session.commit()
        return jsonify({'action': 'removed', 'message': 'Article retiré des favoris'})
    else:
        # Ajouter aux favoris
        favorite = Favorite(user_id=current_user.id, post_id=post_id)
        db.session.add(favorite)
        
        # Envoyer une notification à l'auteur de l'article
        if post.auteur and current_user.id != post.auteur.id:
            send_notification(
                user_id=post.auteur.id,
                notification_type='favorite',
                message=f"{current_user.username} a ajouté votre article '{post.titre}' à ses favoris",
                data={'post_id': post.id, 'post_slug': post.slug, 'user_id': current_user.id, 'username': current_user.username}
            )
        
        db.session.commit()
        return jsonify({'action': 'added', 'message': 'Article ajouté aux favoris'})

@app.route('/favorites')
@login_required
def favorites():
    page = request.args.get('page', 1, type=int)
    per_page = 12
    
    favorites_query = Favorite.query.filter_by(user_id=current_user.id).join(Post).order_by(Favorite.created_at.desc())
    favorites_paginated = favorites_query.paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template('favorites.html', favorites=favorites_paginated)

@app.route('/is_favorite/<int:post_id>')
@login_required
def is_favorite(post_id):
    favorite = Favorite.query.filter_by(user_id=current_user.id, post_id=post_id).first()
    return jsonify({'is_favorite': favorite is not None})

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(e):
    db.session.rollback()
    return render_template('500.html'), 500

# Routes pour les notifications
@app.route('/notifications')
@login_required
def notifications():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    notifications_query = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc())
    notifications_paginated = notifications_query.paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template('notifications.html', notifications=notifications_paginated)

@app.route('/api/notifications', methods=['GET'])
@login_required
def get_notifications():
    """API pour récupérer les notifications non lues"""
    unread_only = request.args.get('unread_only', 'false').lower() == 'true'
    
    query = Notification.query.filter_by(user_id=current_user.id)
    if unread_only:
        query = query.filter_by(is_read=False)
    
    notifications = query.order_by(Notification.created_at.desc()).limit(50).all()
    
    return jsonify([{
        'id': n.id,
        'type': n.type,
        'message': n.message,
        'data': json.loads(n.data) if n.data else None,
        'created_at': n.created_at.isoformat(),
        'is_read': n.is_read
    } for n in notifications])

@app.route('/api/notifications/<int:notification_id>/read', methods=['POST'])
@login_required
def api_mark_notification_read(notification_id):
    """Marquer une notification comme lue"""
    notification = Notification.query.filter_by(id=notification_id, user_id=current_user.id).first_or_404()
    notification.is_read = True
    db.session.commit()
    return jsonify({'success': True})

@app.route('/api/notifications/mark_all_read', methods=['POST'])
@login_required
def mark_all_notifications_read():
    """Marquer toutes les notifications comme lues"""
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'success': True})

# Gestionnaires SocketIO pour les notifications temps réel
@socketio.on('connect')
def handle_connect():
    """Gère la connexion d'un utilisateur"""
    if current_user.is_authenticated:
        join_room(f'user_{current_user.id}')
        emit('connected', {'message': 'Connecté aux notifications temps réel'})

@socketio.on('disconnect')
def handle_disconnect():
    """Gère la déconnexion d'un utilisateur"""
    if current_user.is_authenticated:
        leave_room(f'user_{current_user.id}')

@socketio.on('join_article')
def handle_join_article(data):
    """Rejoint la salle d'un article pour les commentaires temps réel"""
    article_id = data.get('article_id')
    if article_id:
        join_room(f'article_{article_id}')
        emit('joined_article', {'article_id': article_id})

@socketio.on('leave_article')
def handle_leave_article(data):
    """Quitte la salle d'un article"""
    article_id = data.get('article_id')
    if article_id:
        leave_room(f'article_{article_id}')

def send_notification(user_id, notification_type, message, data=None):
    """Envoie une notification temps réel à un utilisateur"""
    notification = Notification(
        user_id=user_id,
        type=notification_type,
        message=message,
        data=json.dumps(data) if data else None,
        created_at=datetime.now(timezone.utc)
    )
    db.session.add(notification)
    db.session.commit()

    # Émettre la notification via SocketIO
    socketio.emit('notification', {
        'id': notification.id,
        'type': notification_type,
        'message': message,
        'data': data,
        'created_at': notification.created_at.isoformat()
    }, room=f'user_{user_id}')

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Migration : remplacer 'Télé' par 'Divertissement'
        posts_to_update = Post.query.filter_by(categorie='Télé').all()
        for post in posts_to_update:
            post.categorie = 'Divertissement'
        db.session.commit()
    app.run(debug=True)
    socketio.run(app, debug=True)