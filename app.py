from flask import Flask, render_template, request, redirect, url_for, flash, abort, make_response, jsonify
from models import db, Post, User, Comment, View, Person, Visit, Like, ArticleView, Share, Tag
import os
from slugify import slugify
from datetime import datetime, timedelta, date
from flask_login import LoginManager, login_required, logout_user, current_user, login_user
from werkzeug.utils import secure_filename
from PIL import Image

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///magazine.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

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

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin')
        admin.set_password('password')
        db.session.add(admin)
        db.session.commit()

@app.before_request
def count_view():
    if request.endpoint in ['index', 'article', 'search', 'about', 'contact']:
        today = datetime.utcnow().date()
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
    return render_template('index.html', hero_post=hero_post, other_posts=other_posts, pagination=pagination)

@app.route('/article/<slug>', methods=['GET', 'POST'])
def article(slug):
    post = db.session.query(Post).filter_by(slug=slug).first()
    if not post:
        abort(404)
    if request.method == 'POST':
        auteur_nom = request.form.get('auteur_nom')
        contenu = request.form.get('contenu')
        if auteur_nom and contenu:
            comment = Comment(auteur_nom=auteur_nom, contenu=contenu, post_id=post.id)
            db.session.add(comment)
            db.session.commit()
            flash('Commentaire ajouté avec succès.')
        else:
            flash('Veuillez remplir tous les champs.')
        return redirect(url_for('article', slug=slug))
    comments = Comment.query.filter_by(post_id=post.id).order_by(Comment.date_publication.desc()).all()
    likes = Like.query.filter_by(post_id=post.id, type='like').count()
    dislikes = Like.query.filter_by(post_id=post.id, type='dislike').count()
    return render_template('article.html', post=post, comments=comments, likes=likes, dislikes=dislikes)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    if query:
        posts = Post.query.filter(
            db.or_(
                Post.titre.contains(query),
                Post.contenu.contains(query),
                Post.categorie.contains(query),
                Post.tags.any(Tag.name.contains(query))
            )
        ).order_by(Post.date_publication.desc()).all()
    else:
        posts = []
    return render_template('search.html', posts=posts, query=query)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.route('/people')
def people():
    persons = Person.query.order_by(Person.nom).all()
    return render_template('people.html', persons=persons)

@app.route('/person/<slug>')
def person(slug):
    person = Person.query.filter_by(slug=slug).first()
    if not person:
        abort(404)
    return render_template('person.html', person=person)

@app.route('/tags')
def tags():
    tags = Tag.query.order_by(Tag.name).all()
    return render_template('tags.html', tags=tags)

@app.route('/tag/<slug>')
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
            login_user(user)
            return redirect(url_for('admin'))
        else:
            flash('Identifiants invalides')
    return render_template('login.html')

@app.route('/admin/users')
@login_required
def manage_users():
    users = User.query.all()
    return render_template('users.html', users=users)

@app.route('/admin/users/add', methods=['GET', 'POST'])
@login_required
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
        user = User(username=username, nom=nom, prenom=prenom, bio=bio, instagram=instagram, twitter=twitter, facebook=facebook, linkedin=linkedin, photo_profil=photo_profil)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('manage_users'))
    return render_template('add_user.html')

@app.route('/admin/users/edit/<int:id>', methods=['GET', 'POST'])
@login_required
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
        if request.form['password']:
            user.set_password(request.form['password'])
        db.session.commit()
        return redirect(url_for('manage_users'))
    return render_template('edit_user.html', user=user)

@app.route('/admin/users/delete/<int:id>')
@login_required
def delete_user(id):
    user = db.session.get(User, id)
    if not user:
        abort(404)
    if user.username != 'admin':  # Prevent deleting main admin
        db.session.delete(user)
        db.session.commit()
    return redirect(url_for('manage_users'))

@app.route('/admin/comments')
@login_required
def manage_comments():
    comments = Comment.query.order_by(Comment.date_publication.desc()).all()
    return render_template('comments.html', comments=comments)

@app.route('/admin/comments/delete/<int:id>')
@login_required
def delete_comment(id):
    comment = db.session.get(Comment, id)
    if not comment:
        abort(404)
    db.session.delete(comment)
    db.session.commit()
    return redirect(url_for('manage_comments'))

@app.route('/admin/people')
@login_required
def manage_people():
    persons = Person.query.all()
    return render_template('people_admin.html', persons=persons)

@app.route('/admin/people/add', methods=['GET', 'POST'])
@login_required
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
@login_required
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
@login_required
def delete_person(id):
    person = db.session.get(Person, id)
    if not person:
        abort(404)
    db.session.delete(person)
    db.session.commit()
    return redirect(url_for('manage_people'))

@app.route('/admin/stats')
@login_required
def stats():
    total_posts = Post.query.count()
    posts_today = Post.query.filter(db.func.date(Post.date_publication) == datetime.utcnow().date()).count()
    total_views = db.session.query(db.func.sum(View.count)).scalar() or 0
    views_today = View.query.filter_by(date=datetime.utcnow().date()).first()
    views_today_count = views_today.count if views_today else 0
    total_comments = Comment.query.count()
    total_likes = Like.query.filter_by(type='like').count()
    total_dislikes = Like.query.filter_by(type='dislike').count()
    total_unique_visits = Visit.query.distinct(Visit.ip).count()
    unique_visits_today = Visit.query.filter_by(date=datetime.utcnow().date()).distinct(Visit.ip).count()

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
@login_required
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
        unique_views = ArticleView.query.filter_by(post_id=post.id).distinct(ArticleView.ip).count()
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
@login_required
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
@login_required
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
@login_required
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

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Migration : remplacer 'Télé' par 'Divertissement'
        posts_to_update = Post.query.filter_by(categorie='Télé').all()
        for post in posts_to_update:
            post.categorie = 'Divertissement'
        db.session.commit()
    app.run(debug=True)