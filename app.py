from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'transitpro-secret-2024')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///transitpro.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ══════════════════════════════════════
# MODELS
# ══════════════════════════════════════

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='agent')  # directeur, agent, visualiseur
    actif = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(150), nullable=False)
    ice = db.Column(db.String(50), unique=True, nullable=False)
    adresse = db.Column(db.String(250))
    email = db.Column(db.String(100))
    tel = db.Column(db.String(30))
    bureau_defaut = db.Column(db.String(50))
    regime_defaut = db.Column(db.String(10))
    ops_an = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    repertoires = db.relationship('Repertoire', backref='client_ref', lazy=True)

class Repertoire(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.String(50), unique=True, nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey('client.id'), nullable=False)
    marchandise = db.Column(db.String(250))
    bureau = db.Column(db.String(50), nullable=False)
    regime = db.Column(db.String(10), nullable=False)
    num_dum = db.Column(db.String(50))
    valeur = db.Column(db.Float, default=0)
    statut = db.Column(db.String(20), default='OUVERT')
    date_ouverture = db.Column(db.Date)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    facture = db.relationship('Facture', backref='repertoire_ref', uselist=False)

class Facture(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.String(20), unique=True, nullable=False)
    repertoire_id = db.Column(db.Integer, db.ForeignKey('repertoire.id'), nullable=False)
    date_facture = db.Column(db.Date, nullable=False)
    total_ht = db.Column(db.Float, default=0)
    total_tva20 = db.Column(db.Float, default=0)
    total_tva_reg = db.Column(db.Float, default=0)
    total_ttc = db.Column(db.Float, default=0)
    tva_reg_taux = db.Column(db.Float, default=0)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    lignes = db.relationship('LigneFacture', backref='facture_ref', lazy=True, cascade='all, delete-orphan')

class LigneFacture(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facture_id = db.Column(db.Integer, db.ForeignKey('facture.id'), nullable=False)
    prestation = db.Column(db.String(100), nullable=False)
    soumis_tva = db.Column(db.Boolean, default=False)
    montant_ht = db.Column(db.Float, default=0)
    tva20 = db.Column(db.Float, default=0)
    tva_reg = db.Column(db.Float, default=0)
    ttc = db.Column(db.Float, default=0)

# ══════════════════════════════════════
# AUTH DECORATORS
# ══════════════════════════════════════

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            user = User.query.get(session['user_id'])
            if not user or user.role not in roles:
                flash('Accès refusé — permissions insuffisantes', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated
    return decorator

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# ══════════════════════════════════════
# CONSTANTS
# ══════════════════════════════════════

BUREAUX = [
    'Casa Port 309', 'Casa Extérieure 300', 'Casa Aérienne 301',
    'Nador 602', 'Tanger 401', 'Tanger Med 411',
    'Agadir 503', 'Oujda 612', 'Marrakech 504', 'Rabat 212'
]
REGIMES = ['010', '022', '023', '044', '060', '083', '761', '114', '521', '720']
TVA_REG = {'Casa Port 309': 0.03, 'Nador 602': 0.025}
PRESTATIONS = [
    {'nom': 'FORFAIT', 'tva': True},
    {'nom': 'OUVERTURE DOSSIER', 'tva': True},
    {'nom': 'ONSSA', 'tva': False},
    {'nom': 'DOCUMENT', 'tva': False},
    {'nom': 'PRESTATION MCIA', 'tva': False},
    {'nom': 'ÉCHANGE', 'tva': False},
    {'nom': 'SURESTARIE', 'tva': False},
    {'nom': 'MAGASINAGE', 'tva': False},
    {'nom': 'FRAIS MANUTENTION', 'tva': False},
    {'nom': 'PESAGE', 'tva': False},
    {'nom': 'TRANSPORT', 'tva': False},
    {'nom': 'DIVERS', 'tva': False},
    {'nom': 'LABORATOIRE', 'tva': False},
    {'nom': 'LES ANALYSES', 'tva': False},
    {'nom': 'FACTURE MARSA MAROC', 'tva': False},
    {'nom': 'FACTURE ANP', 'tva': False},
]

# ══════════════════════════════════════
# ROUTES — AUTH
# ══════════════════════════════════════

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username, actif=True).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['user_nom'] = user.nom
            session['user_role'] = user.role
            return redirect(url_for('dashboard'))
        flash('Identifiants incorrects', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ══════════════════════════════════════
# ROUTES — DASHBOARD
# ══════════════════════════════════════

@app.route('/dashboard')
@login_required
def dashboard():
    user = get_current_user()
    stats = {
        'clients': Client.query.count(),
        'repertoires': Repertoire.query.count(),
        'factures': Facture.query.count(),
        'ca_ttc': db.session.query(db.func.sum(Facture.total_ttc)).scalar() or 0,
    }
    recent = Repertoire.query.order_by(Repertoire.created_at.desc()).limit(8).all()
    return render_template('dashboard.html', user=user, stats=stats, recent=recent)

# ══════════════════════════════════════
# ROUTES — CLIENTS
# ══════════════════════════════════════

@app.route('/clients')
@login_required
def clients():
    user = get_current_user()
    q = request.args.get('q', '')
    query = Client.query
    if q:
        query = query.filter(Client.nom.ilike(f'%{q}%') | Client.ice.ilike(f'%{q}%'))
    all_clients = query.order_by(Client.nom).all()
    return render_template('clients.html', user=user, clients=all_clients, q=q, bureaux=BUREAUX, regimes=REGIMES)

@app.route('/clients/nouveau', methods=['POST'])
@role_required('directeur', 'agent')
def nouveau_client():
    nom = request.form.get('nom', '').strip()
    ice = request.form.get('ice', '').strip()
    if not nom or not ice:
        flash('Nom et ICE obligatoires', 'error')
        return redirect(url_for('clients'))
    if Client.query.filter_by(ice=ice).first():
        flash(f'ICE {ice} déjà enregistré', 'error')
        return redirect(url_for('clients'))
    client = Client(
        nom=nom, ice=ice,
        adresse=request.form.get('adresse', ''),
        email=request.form.get('email', ''),
        tel=request.form.get('tel', ''),
        bureau_defaut=request.form.get('bureau_defaut', ''),
        regime_defaut=request.form.get('regime_defaut', ''),
        ops_an=int(request.form.get('ops_an', 0) or 0),
    )
    db.session.add(client)
    db.session.commit()
    flash(f'Client {nom} enregistré ✓', 'success')
    return redirect(url_for('clients'))

# ══════════════════════════════════════
# ROUTES — RÉPERTOIRES
# ══════════════════════════════════════

@app.route('/repertoires')
@login_required
def repertoires():
    user = get_current_user()
    q = request.args.get('q', '')
    query = Repertoire.query.join(Client)
    if q:
        query = query.filter(Repertoire.numero.ilike(f'%{q}%') | Client.nom.ilike(f'%{q}%'))
    all_reps = query.order_by(Repertoire.created_at.desc()).all()
    all_clients = Client.query.order_by(Client.nom).all()
    return render_template('repertoires.html', user=user, repertoires=all_reps, clients=all_clients, today=datetime.today().strftime('%Y-%m-%d'),
                           bureaux=BUREAUX, regimes=REGIMES, q=q)

@app.route('/repertoires/check/<numero>')
@login_required
def check_repertoire(numero):
    exists = Repertoire.query.filter_by(numero=numero).first()
    if exists:
        return jsonify({'disponible': False, 'message': f'"{numero}" déjà utilisé par {exists.client_ref.nom}'})
    return jsonify({'disponible': True, 'message': 'Disponible ✓'})

@app.route('/repertoires/nouveau', methods=['POST'])
@role_required('directeur', 'agent')
def nouveau_repertoire():
    numero = request.form.get('numero', '').strip()
    client_id = request.form.get('client_id')
    bureau = request.form.get('bureau', '').strip()
    regime = request.form.get('regime', '').strip()
    if not numero or not client_id or not bureau or not regime:
        flash('Champs obligatoires manquants', 'error')
        return redirect(url_for('repertoires'))
    if Repertoire.query.filter_by(numero=numero).first():
        flash(f'Répertoire "{numero}" déjà utilisé — impossible de l\'attribuer à nouveau', 'error')
        return redirect(url_for('repertoires'))
    date_str = request.form.get('date_ouverture')
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date() if date_str else datetime.today().date()
    rep = Repertoire(
        numero=numero, client_id=int(client_id),
        marchandise=request.form.get('marchandise', ''),
        bureau=bureau, regime=regime,
        num_dum=request.form.get('num_dum', ''),
        valeur=float(request.form.get('valeur', 0) or 0),
        statut=request.form.get('statut', 'OUVERT'),
        date_ouverture=date_obj,
        created_by=session['user_id'],
    )
    db.session.add(rep)
    db.session.commit()
    flash(f'Répertoire {numero} enregistré ✓', 'success')
    return redirect(url_for('repertoires'))

# ══════════════════════════════════════
# ROUTES — FACTURES
# ══════════════════════════════════════

@app.route('/factures')
@login_required
def factures():
    user = get_current_user()
    q = request.args.get('q', '')
    query = Facture.query.join(Repertoire).join(Client)
    if q:
        query = query.filter(Facture.numero.ilike(f'%{q}%') | Client.nom.ilike(f'%{q}%'))
    all_facs = query.order_by(Facture.created_at.desc()).all()
    # Only unfactured repertoires
    reps_libres = Repertoire.query.filter(~Repertoire.facture.has()).order_by(Repertoire.numero).all()
    return render_template('factures.html', user=user, factures=all_facs, prestations=PRESTATIONS, today=datetime.today().strftime('%Y-%m-%d'),
                           tva_reg=TVA_REG, repertoires_libres=reps_libres, q=q)

@app.route('/factures/get_rep_info/<int:rep_id>')
@login_required
def get_rep_info(rep_id):
    rep = Repertoire.query.get_or_404(rep_id)
    return jsonify({
        'bureau': rep.bureau,
        'regime': rep.regime,
        'client_nom': rep.client_ref.nom,
        'client_ice': rep.client_ref.ice,
        'client_adresse': rep.client_ref.adresse or '',
        'tva_reg': TVA_REG.get(rep.bureau, 0),
    })

@app.route('/factures/nouveau', methods=['POST'])
@role_required('directeur', 'agent')
def nouvelle_facture():
    rep_id = request.form.get('repertoire_id')
    date_str = request.form.get('date_facture')
    if not rep_id or not date_str:
        flash('Champs obligatoires manquants', 'error')
        return redirect(url_for('factures'))
    rep = Repertoire.query.get_or_404(int(rep_id))
    if rep.facture:
        flash('Ce répertoire est déjà facturé', 'error')
        return redirect(url_for('factures'))

    # Auto-numero
    last = Facture.query.order_by(Facture.id.desc()).first()
    next_n = (last.id + 1) if last else 1
    numero = f'FAC-{next_n:04d}'
    while Facture.query.filter_by(numero=numero).first():
        next_n += 1
        numero = f'FAC-{next_n:04d}'

    tva_reg_taux = TVA_REG.get(rep.bureau, 0)
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()

    facture = Facture(
        numero=numero, repertoire_id=rep.id,
        date_facture=date_obj,
        tva_reg_taux=tva_reg_taux,
        created_by=session['user_id'],
    )
    db.session.add(facture)
    db.session.flush()

    total_ht = total_tva20 = total_tva_reg = 0
    for p in PRESTATIONS:
        key = f"ht_{p['nom'].replace(' ', '_').replace('É', 'E').replace('È', 'E')}"
        ht = float(request.form.get(key, 0) or 0)
        if ht <= 0:
            continue
        t20 = ht * 0.2 if p['tva'] else 0
        treg = ht * tva_reg_taux if p['tva'] else 0
        ttc = ht + t20 + treg
        ligne = LigneFacture(
            facture_id=facture.id, prestation=p['nom'],
            soumis_tva=p['tva'], montant_ht=ht,
            tva20=t20, tva_reg=treg, ttc=ttc
        )
        db.session.add(ligne)
        total_ht += ht; total_tva20 += t20; total_tva_reg += treg

    facture.total_ht = total_ht
    facture.total_tva20 = total_tva20
    facture.total_tva_reg = total_tva_reg
    facture.total_ttc = total_ht + total_tva20 + total_tva_reg

    rep.statut = 'CLÔTURÉ'
    db.session.commit()
    flash(f'Facture {numero} émise ✓', 'success')
    return redirect(url_for('factures'))

@app.route('/factures/<int:fac_id>')
@login_required
def voir_facture(fac_id):
    user = get_current_user()
    fac = Facture.query.get_or_404(fac_id)
    return render_template('facture_print.html', user=user, fac=fac, tva_reg=TVA_REG)

# ══════════════════════════════════════
# ROUTES — UTILISATEURS (directeur only)
# ══════════════════════════════════════

@app.route('/utilisateurs')
@role_required('directeur')
def utilisateurs():
    user = get_current_user()
    all_users = User.query.order_by(User.created_at).all()
    return render_template('utilisateurs.html', user=user, users=all_users)

@app.route('/utilisateurs/nouveau', methods=['POST'])
@role_required('directeur')
def nouvel_utilisateur():
    nom = request.form.get('nom', '').strip()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    role = request.form.get('role', 'agent')
    if not nom or not username or not password:
        flash('Tous les champs sont obligatoires', 'error')
        return redirect(url_for('utilisateurs'))
    if User.query.filter_by(username=username).first():
        flash(f'Nom d\'utilisateur "{username}" déjà pris', 'error')
        return redirect(url_for('utilisateurs'))
    u = User(nom=nom, username=username, role=role)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    flash(f'Utilisateur {nom} créé ✓', 'success')
    return redirect(url_for('utilisateurs'))

@app.route('/utilisateurs/<int:uid>/toggle', methods=['POST'])
@role_required('directeur')
def toggle_utilisateur(uid):
    u = User.query.get_or_404(uid)
    if u.role == 'directeur':
        flash('Impossible de désactiver un directeur', 'error')
        return redirect(url_for('utilisateurs'))
    u.actif = not u.actif
    db.session.commit()
    flash(f'Utilisateur {u.nom} {"activé" if u.actif else "désactivé"} ✓', 'success')
    return redirect(url_for('utilisateurs'))

@app.route('/utilisateurs/<int:uid>/reset_password', methods=['POST'])
@role_required('directeur')
def reset_password(uid):
    u = User.query.get_or_404(uid)
    new_pw = request.form.get('new_password', '')
    if not new_pw or len(new_pw) < 4:
        flash('Mot de passe trop court (min 4 caractères)', 'error')
        return redirect(url_for('utilisateurs'))
    u.set_password(new_pw)
    db.session.commit()
    flash(f'Mot de passe de {u.nom} réinitialisé ✓', 'success')
    return redirect(url_for('utilisateurs'))

# ══════════════════════════════════════
# INIT DB
# ══════════════════════════════════════

def init_db():
    with app.app_context():
        db.create_all()
        # Create default directeur if none exists
        if not User.query.filter_by(role='directeur').first():
            admin = User(nom='Directeur', username='admin', role='directeur')
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print('✓ Compte directeur créé: admin / admin123')

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
