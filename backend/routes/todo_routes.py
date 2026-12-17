from flask import Blueprint, request, jsonify
from datetime import datetime
from models.tables import db, Todo, Mail

def create_todo_routes(session_manager, todo_service):
    todo_bp = Blueprint('todo', __name__)
    
    @todo_bp.route('/api/todos', methods=['GET', 'POST', 'PUT', 'DELETE'])
    def manage_todos():
        """Todo management API"""
        try:
            if request.method == 'GET':
                user_email = request.args.get('email')
            else:
                user_email = request.json.get('email') if request.json else None
                
            if not user_email:
                return jsonify({"error": "Email is required."}), 400
            
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            if request.method == 'GET':
                # Fetch todo list from DB
                db_todos = Todo.query.filter_by(user_email=user_email).all()
                todos = [{
                    'id': todo.todo_id,
                    'title': todo.title,
                    'type': todo.type,
                    'description': todo.event or '',
                    'date': todo.date.strftime('%Y-%m-%d') if todo.date else None,
                    'time': todo.time,
                    'priority': todo.priority,
                    'status': todo.status,
                    'mail_id': todo.mail_id
                } for todo in db_todos]
                
                return jsonify({
                    "success": True,
                    "todos": todos,
                    "total_count": len(todos)
                })
            
            elif request.method == 'POST':
                # Add new todo to DB
                data = request.json
                
                # Duplicate check
                title = data.get('title', '').strip()
                todo_type = data.get('type', 'task')
                
                existing_todo = Todo.query.filter_by(
                    user_email=user_email,
                    title=title,
                    type=todo_type
                ).first()
                
                if existing_todo:
                    return jsonify({
                        "success": False,
                        "error": "Duplicate todo."
                    }), 409
                
                # Date conversion
                todo_date = None
                if data.get('date'):
                    try:
                        todo_date = datetime.strptime(data.get('date'), '%Y-%m-%d').date()
                    except:
                        pass
                
                # Save new todo to DB
                new_todo = Todo(
                    user_email=user_email,
                    title=title,
                    type=todo_type,
                    event=data.get('description', ''),
                    date=todo_date,
                    time=data.get('time'),
                    priority=data.get('priority', 'medium'),
                    status='pending',
                    mail_id=data.get('mail_id')  # null when added manually
                )
                
                db.session.add(new_todo)
                db.session.commit()
                
                return jsonify({
                    "success": True,
                    "todo": {
                        'id': new_todo.todo_id,
                        'title': new_todo.title,
                        'type': new_todo.type,
                        'description': new_todo.event or '',
                        'date': new_todo.date.strftime('%Y-%m-%d') if new_todo.date else None,
                        'time': new_todo.time,
                        'priority': new_todo.priority,
                        'status': new_todo.status,
                        'mail_id': new_todo.mail_id
                    },
                    "message": "Todo added."
                })
            
            elif request.method == 'PUT':
                # Update todo in DB
                data = request.json
                todo_id = data.get('id')
                
                todo = Todo.query.filter_by(todo_id=todo_id, user_email=user_email).first()
                
                if not todo:
                    return jsonify({"error": "Todo not found."}), 404
                
                # Updatable fields
                if 'status' in data:
                    todo.status = data['status']
                if 'date' in data:
                    try:
                        todo.date = datetime.strptime(data['date'], '%Y-%m-%d').date() if data['date'] else None
                    except:
                        pass
                if 'time' in data:
                    todo.time = data['time']
                if 'priority' in data:
                    todo.priority = data['priority']
                
                db.session.commit()
                
                return jsonify({
                    "success": True,
                    "message": "Todo updated."
                })
            
            elif request.method == 'DELETE':
                # Delete todo from DB
                data = request.json
                todo_id = data.get('id')
                
                todo = Todo.query.filter_by(todo_id=todo_id, user_email=user_email).first()
                
                if not todo:
                    return jsonify({"error": "Todo not found."}), 404
                
                db.session.delete(todo)
                db.session.commit()
                
                return jsonify({
                    "success": True,
                    "message": "Todo deleted."
                })
            
        except Exception as e:
            print(f"[❌ Todo] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @todo_bp.route('/api/extract-todos', methods=['POST'])
    def extract_todos():
        """Extract todos from emails"""
        try:
            data = request.get_json()
            user_email = data.get("email", "")
            email_ids = data.get("email_ids", [])
            
            print(f"[📋 Todo extraction] user: {user_email}")
            
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            # 1. Fetch mail data from DB (DB instead of session)
            if email_ids:
                # Process only specific mails
                db_mails = Mail.query.filter(
                    Mail.user_email == user_email,
                    Mail.mail_id.in_(email_ids)
                ).all()
            else:
                # Process all mails
                db_mails = Mail.query.filter_by(user_email=user_email).all()
            
            emails_to_process = [{
                'id': mail.mail_id,
                'subject': mail.subject,
                'body': mail.body,
                'from': mail.from_,
                'date': mail.date.strftime('%Y-%m-%d %H:%M:%S') if mail.date else ''
            } for mail in db_mails]
            
            # 2. Fetch existing todos from DB
            existing_todos = Todo.query.filter_by(user_email=user_email).all()
            existing_keys = {f"{todo.title.lower().strip()}_{todo.type}" for todo in existing_todos}
            
            all_todos = []
            processed_count = 0
            new_count = 0
            
            for email_data in emails_to_process:
                try:
                    result = todo_service.extract_todos_from_email(
                        email_body=email_data.get('body', ''),
                        email_subject=email_data.get('subject', ''),
                        email_from=email_data.get('from', ''),
                        email_date=email_data.get('date', '')
                    )
                    
                    if result['success']:
                        for todo in result['todos']:
                            # 2. Duplicate check
                            todo_key = f"{todo['title'].lower().strip()}_{todo['type']}"
                            
                            if todo_key not in existing_keys:
                                # 3. Save to DB if not a duplicate
                                todo_date = None
                                if todo.get('date'):
                                    try:
                                        todo_date = datetime.strptime(todo['date'], '%Y-%m-%d').date()
                                    except:
                                        pass
                                
                                new_todo = Todo(
                                    user_email=user_email,
                                    title=todo['title'],
                                    type=todo['type'],
                                    event=todo.get('description', ''),
                                    date=todo_date,
                                    time=todo.get('time'),
                                    priority=todo.get('priority', 'medium'),
                                    status='pending',
                                    mail_id=email_data.get('id')
                                )
                                
                                db.session.add(new_todo)
                                existing_keys.add(todo_key)  # also prevent duplicates in memory
                                
                                # Add data for response
                                all_todos.append({
                                    'title': todo['title'],
                                    'type': todo['type'],
                                    'description': todo.get('description', ''),
                                    'date': todo.get('date'),
                                    'time': todo.get('time'),
                                    'priority': todo.get('priority', 'medium'),
                                    'status': 'pending',
                                    'mail_id': email_data.get('id')
                                })
                                new_count += 1
                        
                        processed_count += 1
                        
                except Exception as e:
                    print(f"[❌ TodoExtraction] {str(e)}")
                    continue
            
            # Commit to DB
            db.session.commit()
            
            # Fetch final todo list
            final_todos = Todo.query.filter_by(user_email=user_email).all()
            todos_response = [{
                'id': todo.todo_id,
                'title': todo.title,
                'type': todo.type,
                'description': todo.event or '',
                'date': todo.date.strftime('%Y-%m-%d') if todo.date else None,
                'time': todo.time,
                'priority': todo.priority,
                'status': todo.status,
                'mail_id': todo.mail_id
            } for todo in final_todos]
            
            print(f"[✅ TodoExtraction] {len(todos_response)} total ({new_count} new)")
            
            return jsonify({
                "success": True,
                "todos": todos_response,
                "total_count": len(todos_response),
                "new_todos": new_count,
                "processed_emails": processed_count
            })
            
        except Exception as e:
            print(f"[❌ TodoExtraction] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @todo_bp.route('/api/todos/cleanup-duplicates', methods=['POST'])
    def cleanup_duplicates():
        """Clean up duplicate todos"""
        try:
            data = request.get_json()
            user_email = data.get("email", "")
            
            if not user_email:
                return jsonify({"error": "Email is required."}), 400
            
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            # Fetch all todos for the user from DB
            todos = Todo.query.filter_by(user_email=user_email).all()
            original_count = len(todos)
            
            print(f"[🔄 Duplicate cleanup started] {original_count} todos")
            
            # Duplicate removal logic
            seen_todos = set()
            todos_to_keep = []
            todos_to_remove = []
            
            for todo in todos:
                todo_key = f"{todo.title.lower().strip()}_{todo.type}"
                
                if todo_key not in seen_todos:
                    seen_todos.add(todo_key)
                    todos_to_keep.append(todo)
                else:
                    todos_to_remove.append(todo)
                    print(f"[🗑️ Duplicate removed] {todo.title} ({todo.type})")
            
            # Delete duplicate todos from DB
            for todo in todos_to_remove:
                db.session.delete(todo)
            
            db.session.commit()
            
            removed_count = len(todos_to_remove)
            remaining_count = len(todos_to_keep)
            
            print(f"[✅ DuplicateCleanup] {removed_count} removed, {remaining_count} remaining")
            
            return jsonify({
                "success": True,
                "message": f"{removed_count} duplicate todos removed.",
                "removed_count": removed_count,
                "remaining_count": remaining_count,
                "original_count": original_count
            })
            
        except Exception as e:
            print(f"[❌ DuplicateCleanup] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    return todo_bp