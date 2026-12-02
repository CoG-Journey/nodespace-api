from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from urllib.parse import urlparse
from datetime import datetime, timezone
import uuid
import os
app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')
db = SQLAlchemy(app)

# Allowed values (the database CHECK rules say the same thing)
NODE_TYPES = ['brand', 'game', 'post', 'person', 'event', 'community', 'link']
CONNECTION_LABELS = ['published_by', 'remix_of', 'featured_at', 'part_of']


def now_utc():
    # The current time, with the time zone attached
    return datetime.now(timezone.utc)


# ---------- MODELS (each one mirrors a table in schema.sql) ----------

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    handle = db.Column(db.String(30), nullable=False)
    display_name = db.Column(db.String(50))
    email = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False)


class Node(db.Model):
    __tablename__ = 'nodes'
    id = db.Column(db.Integer, primary_key=True)
    public_id = db.Column(db.Uuid, default=uuid.uuid4)   # a new random UUID for each node
    title = db.Column(db.String(100), nullable=False)
    node_type = db.Column(db.String(20), nullable=False)
    description = db.Column(db.Text)
    source_url = db.Column(db.String(500))
    source_domain = db.Column(db.String(255))
    content_origin = db.Column(db.String(10), nullable=False)
    archived_at = db.Column(db.DateTime(timezone=True))
    # default=now_utc (no parentheses) = "call now_utc when the row is created"
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)
    updated_at = db.Column(db.DateTime(timezone=True), default=now_utc)


class NodeManager(db.Model):
    __tablename__ = 'node_managers'
    # two primary_key=True columns = the primary key is the PAIR (node_id, user_id)
    node_id = db.Column(db.Integer, db.ForeignKey('nodes.id'), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), primary_key=True)
    role = db.Column(db.String(10), nullable=False)


class Connection(db.Model):
    __tablename__ = 'connections'
    id = db.Column(db.Integer, primary_key=True)
    from_node_id = db.Column(db.Integer, db.ForeignKey('nodes.id'), nullable=False)
    to_node_id = db.Column(db.Integer, db.ForeignKey('nodes.id'), nullable=False)
    label = db.Column(db.String(20), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))


# ---------- HELPERS ----------

def get_acting_user(data):
    # Fake login: the request says who is acting with "acting_user_id"
    if data is None:
        return None
    return User.query.filter_by(id=data.get('acting_user_id'), is_active=True).first()


def is_node_creator(user, node_id):
    row = NodeManager.query.filter_by(node_id=node_id, user_id=user.id, role='creator').first()
    return row is not None


def get_domain(url):
    # "https://www.youtube.com/watch?v=abc" -> "www.youtube.com"
    if not url:
        return None
    return urlparse(url).netloc


def node_to_dict(node):
    # Look up who created the node, to show "by @jordan"
    creator_id = None
    creator_handle = None
    creator_row = NodeManager.query.filter_by(node_id=node.id, role='creator').first()
    if creator_row is not None:
        creator = User.query.filter_by(id=creator_row.user_id).first()
        creator_id = creator.id
        creator_handle = creator.handle

    return {
        'id': node.id,
        'public_id': str(node.public_id),
        'title': node.title,
        'node_type': node.node_type,
        'description': node.description,
        'source_url': node.source_url,
        'source_domain': node.source_domain,
        'content_origin': node.content_origin,
        'archived': node.archived_at is not None,
        'creator_id': creator_id,
        'creator_handle': creator_handle
    }


# ---------- USERS ----------

@app.route('/api/v1/users', methods=['GET'])
def get_users():
    users = User.query.order_by(User.id).all()

    user_list = []
    for user in users:
        user_data = {
            'id': user.id,
            'handle': user.handle,
            'display_name': user.display_name,
            'email': user.email,
            'is_active': user.is_active,
            'is_admin': user.is_admin
        }
        user_list.append(user_data)

    return jsonify(user_list)

# CREATE: add a new user from the JSON the page sends
@app.route('/api/v1/users', methods=['POST'])
def create_user():
    data = request.get_json()

    # No @ in the handle: the page adds the @ itself
    if '@' in data['handle']:
        return jsonify({'error': 'handle cannot contain @'}), 400

    # No duplicates: check if the handle or email is already used
    if User.query.filter_by(handle=data['handle']).first() is not None:
        return jsonify({'error': 'handle is already taken'}), 409
    if User.query.filter_by(email=data['email']).first() is not None:
        return jsonify({'error': 'email is already used'}), 409

    user = User(
        handle=data['handle'],
        display_name=data['display_name'],
        email=data['email'],
        is_active=True,
        is_admin=False      # nobody can make themselves admin through the API
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({'id': user.id, 'handle': user.handle}), 201


# UPDATE: change only the display name (PATCH)
@app.route('/api/v1/users/<int:user_id>', methods=['PATCH'])
def update_user(user_id):
    user = User.query.filter_by(id=user_id).first()
    if user is None:
        return jsonify({'error': 'user not found'}), 404

    data = request.get_json()
    user.display_name = data['display_name']
    db.session.commit()
    return jsonify({'id': user.id, 'display_name': user.display_name})


# DELETE: deactivate the user instead of deleting the row
# Allowed for: an admin, or the user themselves
@app.route('/api/v1/users/<int:user_id>', methods=['DELETE'])
def deactivate_user(user_id):
    user = User.query.filter_by(id=user_id).first()
    if user is None:
        return jsonify({'error': 'user not found'}), 404

    acting_user = get_acting_user(request.get_json())
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not acting_user.is_admin and acting_user.id != user.id:
        return jsonify({'error': 'only an admin or the user themselves can deactivate this account'}), 403

    user.is_active = False
    db.session.commit()
    return jsonify({'id': user.id, 'is_active': user.is_active})


# ---------- NODES ----------

# CREATE: make a node, and save the acting user as its creator
@app.route('/api/v1/nodes', methods=['POST'])
def create_node():
    data = request.get_json()
    acting_user = get_acting_user(data)
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not data.get('title'):
        return jsonify({'error': 'title is required'}), 400
    if data.get('node_type') not in NODE_TYPES:
        return jsonify({'error': 'node_type must be one of: ' + ', '.join(NODE_TYPES)}), 400

    # A link points at someone else's page, so it is always "external"
    content_origin = 'original'
    if data['node_type'] == 'link':
        content_origin = 'external'

    node = Node(
        title=data['title'],
        node_type=data['node_type'],
        description=data.get('description'),
        source_url=data.get('source_url'),
        source_domain=get_domain(data.get('source_url')),
        content_origin=content_origin
    )
    db.session.add(node)
    # flush sends the INSERT now so node.id exists, but doesn't commit yet.
    # The node and its creator row then commit together.
    db.session.flush()

    creator = NodeManager(node_id=node.id, user_id=acting_user.id, role='creator')
    db.session.add(creator)
    db.session.commit()
    return jsonify(node_to_dict(node)), 201


# READ: list nodes. ?type=game filters; archived ones are hidden unless ?include_archived=true
@app.route('/api/v1/nodes', methods=['GET'])
def get_nodes():
    query = Node.query
    if request.args.get('type'):
        query = query.filter_by(node_type=request.args.get('type'))
    if request.args.get('include_archived') != 'true':
        query = query.filter_by(archived_at=None)
    nodes = query.order_by(Node.id).all()

    node_list = []
    for node in nodes:
        node_list.append(node_to_dict(node))
    return jsonify(node_list)


# READ: one node (archived ones still open by direct link)
@app.route('/api/v1/nodes/<int:node_id>', methods=['GET'])
def get_node(node_id):
    node = Node.query.filter_by(id=node_id).first()
    if node is None:
        return jsonify({'error': 'node not found'}), 404
    return jsonify(node_to_dict(node))


# UPDATE: replace the node's fields (PUT = send every field)
# Allowed for: an admin, or the node's creator
@app.route('/api/v1/nodes/<int:node_id>', methods=['PUT'])
def update_node(node_id):
    node = Node.query.filter_by(id=node_id).first()
    if node is None:
        return jsonify({'error': 'node not found'}), 404

    data = request.get_json()
    acting_user = get_acting_user(data)
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not acting_user.is_admin and not is_node_creator(acting_user, node.id):
        return jsonify({'error': 'only an admin or the creator can edit this node'}), 403

    for field in ['title', 'node_type', 'description', 'source_url']:
        if field not in data:
            return jsonify({'error': 'missing field: ' + field}), 400
    if not data['title']:
        return jsonify({'error': 'title is required'}), 400
    if data['node_type'] not in NODE_TYPES:
        return jsonify({'error': 'node_type must be one of: ' + ', '.join(NODE_TYPES)}), 400

    node.title = data['title']
    node.node_type = data['node_type']
    node.description = data['description']
    node.source_url = data['source_url']
    node.source_domain = get_domain(data['source_url'])
    if node.node_type == 'link':
        node.content_origin = 'external'
    node.updated_at = now_utc()
    db.session.commit()
    return jsonify(node_to_dict(node))


# DELETE: archive the node (the row stays so its connections survive and it can be restored)
# Allowed for: an admin, or the node's creator
@app.route('/api/v1/nodes/<int:node_id>', methods=['DELETE'])
def archive_node(node_id):
    node = Node.query.filter_by(id=node_id).first()
    if node is None:
        return jsonify({'error': 'node not found'}), 404

    acting_user = get_acting_user(request.get_json())
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not acting_user.is_admin and not is_node_creator(acting_user, node.id):
        return jsonify({'error': 'only an admin or the creator can delete this node'}), 403

    node.archived_at = now_utc()
    db.session.commit()
    return jsonify(node_to_dict(node))


# UNDO DELETE: restore an archived node
@app.route('/api/v1/nodes/<int:node_id>/restore', methods=['POST'])
def restore_node(node_id):
    node = Node.query.filter_by(id=node_id).first()
    if node is None:
        return jsonify({'error': 'node not found'}), 404

    acting_user = get_acting_user(request.get_json())
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not acting_user.is_admin and not is_node_creator(acting_user, node.id):
        return jsonify({'error': 'only an admin or the creator can restore this node'}), 403

    node.archived_at = None
    db.session.commit()
    return jsonify(node_to_dict(node))


# ---------- CONNECTIONS ----------

# CREATE: link this node to another node with a label
@app.route('/api/v1/nodes/<int:node_id>/connections', methods=['POST'])
def create_connection(node_id):
    data = request.get_json()
    acting_user = get_acting_user(data)
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400

    from_node = Node.query.filter_by(id=node_id).first()
    to_node = Node.query.filter_by(id=data.get('to_node_id')).first()
    if from_node is None or to_node is None:
        return jsonify({'error': 'both nodes must exist'}), 404
    if data.get('label') not in CONNECTION_LABELS:
        return jsonify({'error': 'label must be one of: ' + ', '.join(CONNECTION_LABELS)}), 400
    if from_node.id == to_node.id:
        return jsonify({'error': "a node can't connect to itself"}), 400

    existing = Connection.query.filter_by(
        from_node_id=from_node.id, to_node_id=to_node.id, label=data['label']
    ).first()
    if existing is not None:
        return jsonify({'error': 'that connection already exists'}), 409

    connection = Connection(
        from_node_id=from_node.id,
        to_node_id=to_node.id,
        label=data['label'],
        created_by=acting_user.id
    )
    db.session.add(connection)
    db.session.commit()
    return jsonify({'id': connection.id}), 201


# READ: a node's connections, both directions, with the other node's title
@app.route('/api/v1/nodes/<int:node_id>/connections', methods=['GET'])
def get_connections(node_id):
    node = Node.query.filter_by(id=node_id).first()
    if node is None:
        return jsonify({'error': 'node not found'}), 404

    outgoing = []
    for connection in Connection.query.filter_by(from_node_id=node_id).all():
        other = Node.query.filter_by(id=connection.to_node_id).first()
        outgoing.append({
            'id': connection.id,
            'label': connection.label,
            'node_id': other.id,
            'node_title': other.title,
            'created_by': connection.created_by
        })

    incoming = []
    for connection in Connection.query.filter_by(to_node_id=node_id).all():
        other = Node.query.filter_by(id=connection.from_node_id).first()
        incoming.append({
            'id': connection.id,
            'label': connection.label,
            'node_id': other.id,
            'node_title': other.title,
            'created_by': connection.created_by
        })

    return jsonify({'outgoing': outgoing, 'incoming': incoming})


# DELETE: remove a connection for real (it's just a relationship)
# Allowed for: an admin, or whoever made the connection
@app.route('/api/v1/connections/<int:connection_id>', methods=['DELETE'])
def delete_connection(connection_id):
    connection = Connection.query.filter_by(id=connection_id).first()
    if connection is None:
        return jsonify({'error': 'connection not found'}), 404

    acting_user = get_acting_user(request.get_json())
    if acting_user is None:
        return jsonify({'error': 'pick who you are acting as'}), 400
    if not acting_user.is_admin and acting_user.id != connection.created_by:
        return jsonify({'error': 'only an admin or the person who made it can delete this connection'}), 403

    db.session.delete(connection)
    db.session.commit()
    return jsonify({'deleted': connection_id})


if __name__ == '__main__':
    app.run(debug=True, port=8080)
