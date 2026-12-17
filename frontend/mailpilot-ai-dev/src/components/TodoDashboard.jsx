// components/TodoDashboard.jsx (improved version)
import React, { useState, useEffect } from 'react';
import './TodoDashboard.css';

const TodoDashboard = ({ email, appPassword }) => {
  const [todos, setTodos] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [viewMode, setViewMode] = useState('list'); // 'list', 'calendar', 'stats'
  const [filterType, setFilterType] = useState('all'); // 'all', 'meeting', 'deadline', 'task', 'event'
  const [filterPriority, setFilterPriority] = useState('all'); // 'all', 'high', 'medium', 'low'
  const [selectedDate, setSelectedDate] = useState(new Date());
  
  // ✅ Newly added state
  const [newTodo, setNewTodo] = useState('');
  const [newTodoEmail, setNewTodoEmail] = useState('');
  const [newTodoDueDate, setNewTodoDueDate] = useState('');
  const [showAddForm, setShowAddForm] = useState(false);

  // ✅ Fetch only the todo list from DB (fast loading)
  const loadTodos = async () => {
    setLoading(true);
    setError('');
    
    try {
      console.log('[📋 Loading todo list]');
      
      const response = await fetch(`http://localhost:5001/api/todos?email=${encodeURIComponent(email)}`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include'
      });

      const data = await response.json();

      if (response.ok && data.success) {
        setTodos(data.todos);
        console.log(`[✅ Todo list loaded] ${data.total_count}`);
      } else {
        throw new Error(data.error || 'Failed to load todo list');
      }
    } catch (err) {
      console.error('[❗Todo list load error]', err);
      setError(`Failed to load todo list: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  // Extract todos (for the manual button - re-analyze all emails)
  const extractTodos = async () => {
    setLoading(true);
    setError('');
    
    try {
      console.log('[📋 Todo extraction started] re-analyzing all emails');
      
      const response = await fetch('http://localhost:5001/api/extract-todos', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          email: email,
          app_password: appPassword,
          email_ids: [] // empty array = analyze all mails
        }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        setTodos(data.todos);
        console.log(`[✅ Todo extraction complete] ${data.total_count}`);
      } else {
        throw new Error(data.error || 'Todo extraction failed');
      }
    } catch (err) {
      console.error('[❗Todo extraction error]', err);
      setError(`Todo extraction failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  // ✅ Add new todo
  const addNewTodo = async () => {
    if (!newTodo.trim()) return;

    try {
      const response = await fetch('http://localhost:5001/api/todos', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          email: email,
          type: 'task',
          title: newTodo,
          description: `Todo added manually by the user`,
          date: newTodoDueDate || null,
          time: null,
          priority: 'medium',
          status: 'pending',
          source_email: newTodoEmail || null
        }),
      });

      if (response.ok) {
        setNewTodo('');
        setNewTodoEmail('');
        setNewTodoDueDate('');
        setShowAddForm(false);
        // Reload the latest todo list from DB
        loadTodos();
      }
    } catch (err) {
      console.error('[❗Todo add error]', err);
    }
  };

  // Update todo status
  const updateTodoStatus = async (todoId, newStatus) => {
    try {
      const response = await fetch('http://localhost:5001/api/todos', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          id: todoId,
          status: newStatus,
          email: email
        }),
      });

      if (response.ok) {
        setTodos(todos.map(todo => 
          todo.id === todoId ? { ...todo, status: newStatus } : todo
        ));
      }
    } catch (err) {
      console.error('[❗Todo status update error]', err);
    }
  };

  // ✅ Complete all todos from the same email
  const completeAllByEmail = async (sourceEmail) => {
    if (!sourceEmail) return;

    try {
      const todosByEmail = todos.filter(todo => 
        todo.source_email?.from === sourceEmail && todo.status !== 'completed'
      );

      // Update each todo's status to completed
      const updatePromises = todosByEmail.map(todo => 
        updateTodoStatus(todo.id, 'completed')
      );

      await Promise.all(updatePromises);
      
      console.log(`[✅ Bulk complete by email] ${sourceEmail}: ${todosByEmail.length}`);
    } catch (err) {
      console.error('[❗Bulk complete by email error]', err);
    }
  };

  // ✅ Delete todo
  const deleteTodo = async (todoId) => {
    try {
      const response = await fetch('http://localhost:5001/api/todos', {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          id: todoId,
          email: email
        }),
      });

      if (response.ok) {
        setTodos(todos.filter(todo => todo.id !== todoId));
      }
    } catch (err) {
      console.error('[❗Todo delete error]', err);
    }
  };

  // ✅ Clean up duplicate todos
  const cleanupDuplicates = async () => {
    try {
      const response = await fetch('http://localhost:5001/api/todos/cleanup-duplicates', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          email: email
        }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        alert(`✅ Removed ${data.removed_count} duplicate todos!`);
        // Refresh todo list (load latest data from DB)
        loadTodos();
      } else {
        throw new Error(data.error || 'Duplicate cleanup failed');
      }
    } catch (err) {
      console.error('[❗Duplicate cleanup error]', err);
      setError(`Duplicate cleanup failed: ${err.message}`);
    }
  };

  // Load todo list on component mount (fast DB query)
  useEffect(() => {
    loadTodos();
  }, []);

  // Filtered todos
  const filteredTodos = todos.filter(todo => {
    const typeMatch = filterType === 'all' || todo.type === filterType;
    const priorityMatch = filterPriority === 'all' || todo.priority === filterPriority;
    return typeMatch && priorityMatch;
  });

  // ✅ Group todos by date
  const getTodosByDate = (date) => {
    const dateString = date.toISOString().split('T')[0];
    return filteredTodos.filter(todo => {
      if (!todo.date) return false;
      const todoDateString = todo.date.split('T')[0];
      return todoDateString === dateString;
    });
  };

  // ✅ Todos due today or earlier
  const getTodayAndOverdueTodos = () => {
    const today = new Date().toISOString().split('T')[0];
    return filteredTodos.filter(todo => {
      if (!todo.date) return false;
      const todoDate = todo.date.split('T')[0];
      return todoDate <= today && todo.status !== 'completed';
    });
  };

  // Color by priority
  const getPriorityColor = (priority) => {
    switch (priority) {
      case 'high': return '#ff4757';
      case 'medium': return '#ffa502';
      case 'low': return '#2ed573';
      default: return '#747d8c';
    }
  };

  // Icon by type
  const getTypeIcon = (type) => {
    switch (type) {
      case 'meeting': return '🤝';
      case 'deadline': return '⏰';
      case 'task': return '📋';
      case 'event': return '🎉';
      default: return '📝';
    }
  };

  // Date formatting
  const formatDate = (dateStr) => {
    if (!dateStr) return 'No date';
    try {
      const date = new Date(dateStr);
      return date.toLocaleDateString('ko-KR', {
        month: 'short',
        day: 'numeric',
        weekday: 'short'
      });
    } catch {
      return 'Invalid date';
    }
  };

  // ✅ Calculate days remaining until the due date
  const getDaysUntilDue = (dueDate) => {
    if (!dueDate) return null;
    const today = new Date();
    const due = new Date(dueDate);
    const diffTime = due - today;
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
    return diffDays;
  };

  // ✅ Decide due date color
  const getDueDateColor = (dueDate, completed) => {
    if (completed) return '#a0aec0';
    const days = getDaysUntilDue(dueDate);
    if (days === null) return '#718096';
    if (days < 0) return '#e53e3e'; // overdue
    if (days === 0) return '#dd6b20'; // today
    if (days <= 3) return '#d69e2e'; // within 3 days
    return '#38a169'; // plenty of time
  };

  // ✅ Generate calendar dates
  const generateCalendarDays = (date) => {
    const year = date.getFullYear();
    const month = date.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const startDate = new Date(firstDay);
    startDate.setDate(startDate.getDate() - firstDay.getDay());
    
    const days = [];
    const current = new Date(startDate);
    
    for (let i = 0; i < 42; i++) {
      days.push(new Date(current));
      current.setDate(current.getDate() + 1);
    }
    
    return days;
  };

  const calendarDays = generateCalendarDays(selectedDate);

  // Calculate stats
  const stats = {
    total: todos.length,
    completed: todos.filter(t => t.status === 'completed').length,
    pending: todos.filter(t => t.status === 'pending').length,
    high_priority: todos.filter(t => t.priority === 'high').length,
    today_overdue: getTodayAndOverdueTodos().length
  };

  return (
    <div className="todo-dashboard">
      {/* Header */}
      <div className="todo-header">
        <div className="header-left">
          <h1>📋 Todos</h1>
          <p>Manage todos and schedules automatically extracted from your emails</p>
        </div>
        <div className="header-right">
          <button 
            className="extract-btn"
            onClick={() => setShowAddForm(!showAddForm)}
            style={{ marginRight: '10px', backgroundColor: '#4CAF50' }}
          >
            ➕ Add todo
          </button>
          <button 
            className="extract-btn"
            onClick={cleanupDuplicates}
            style={{ marginRight: '10px', backgroundColor: '#ff6b6b' }}
            title="Remove duplicate todos"
          >
            🗑️ Remove duplicates
          </button>
          <button 
            className="extract-btn"
            onClick={extractTodos}
            disabled={loading}
          >
            {loading ? '🔄 Analyzing...' : '📧 Extract todos from mail'}
          </button>
        </div>
      </div>

      {/* ✅ Add todo form */}
      {showAddForm && (
        <div className="add-todo-form" style={{
          background: 'white',
          padding: '20px',
          borderRadius: '16px',
          marginBottom: '24px',
          border: '1px solid #e2e8f0',
          boxShadow: '0 4px 15px rgba(0,0,0,0.1)'
        }}>
          <h3 style={{ margin: '0 0 16px 0', color: '#1e293b' }}>Add new todo</h3>
          
          <div style={{ display: 'flex', gap: '12px', marginBottom: '16px' }}>
            <input
              type="text"
              value={newTodo}
              onChange={(e) => setNewTodo(e.target.value)}
              placeholder="Enter a todo..."
              style={{
                flex: 1,
                padding: '12px 16px',
                border: '2px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '14px'
              }}
            />
            <input
              type="date"
              value={newTodoDueDate}
              onChange={(e) => setNewTodoDueDate(e.target.value)}
              style={{
                padding: '12px 16px',
                border: '2px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '14px'
              }}
            />
          </div>
          
          <div style={{ display: 'flex', gap: '12px', marginBottom: '16px' }}>
            <input
              type="email"
              value={newTodoEmail}
              onChange={(e) => setNewTodoEmail(e.target.value)}
              placeholder="Related email (optional)"
              style={{
                flex: 1,
                padding: '12px 16px',
                border: '2px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '14px'
              }}
            />
          </div>
          
          <div style={{ display: 'flex', gap: '12px' }}>
            <button
              onClick={addNewTodo}
              disabled={!newTodo.trim()}
              style={{
                padding: '12px 24px',
                background: '#667eea',
                color: 'white',
                border: 'none',
                borderRadius: '8px',
                cursor: newTodo.trim() ? 'pointer' : 'not-allowed',
                opacity: newTodo.trim() ? 1 : 0.5
              }}
            >
              ✅ Add
            </button>
            <button
              onClick={() => setShowAddForm(false)}
              style={{
                padding: '12px 24px',
                background: '#e2e8f0',
                color: '#4a5568',
                border: 'none',
                borderRadius: '8px',
                cursor: 'pointer'
              }}
            >
              ❌ Cancel
            </button>
          </div>
        </div>
      )}

      {/* Stats cards */}
      <div className="stats-cards">
        <div className="stat-card">
          <div className="stat-icon">📊</div>
          <div className="stat-content">
            <div className="stat-number">{stats.total}</div>
            <div className="stat-label">All todos</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon">✅</div>
          <div className="stat-content">
            <div className="stat-number">{stats.completed}</div>
            <div className="stat-label">Completed</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon">⏳</div>
          <div className="stat-content">
            <div className="stat-number">{stats.pending}</div>
            <div className="stat-label">Pending</div>
          </div>
        </div>
        <div className="stat-card high-priority">
          <div className="stat-icon">🔥</div>
          <div className="stat-content">
            <div className="stat-number">{stats.high_priority}</div>
            <div className="stat-label">Urgent</div>
          </div>
        </div>
        <div className="stat-card today">
          <div className="stat-icon">⚠️</div>
          <div className="stat-content">
            <div className="stat-number">{stats.today_overdue}</div>
            <div className="stat-label">Today/overdue</div>
          </div>
        </div>
      </div>

      {/* Filters and view options */}
      <div className="todo-controls">
        <div className="filters">
          <select 
            value={filterType} 
            onChange={(e) => setFilterType(e.target.value)}
            className="filter-select"
          >
            <option value="all">All types</option>
            <option value="meeting">Meeting</option>
            <option value="deadline">Deadline</option>
            <option value="task">Task</option>
            <option value="event">Event</option>
          </select>

          <select 
            value={filterPriority} 
            onChange={(e) => setFilterPriority(e.target.value)}
            className="filter-select"
          >
            <option value="all">All priorities</option>
            <option value="high">Urgent</option>
            <option value="medium">Normal</option>
            <option value="low">Low</option>
          </select>
        </div>

        <div className="view-modes">
          <button
            className={`view-btn ${viewMode === 'list' ? 'active' : ''}`}
            onClick={() => setViewMode('list')}
          >
            📋 List
          </button>
          <button
            className={`view-btn ${viewMode === 'calendar' ? 'active' : ''}`}
            onClick={() => setViewMode('calendar')}
          >
            📅 Calendar
          </button>
        </div>
      </div>

      {/* Error message */}
      {error && (
        <div className="error-message">
          ❌ {error}
        </div>
      )}

      {/* Loading state */}
      {loading && (
        <div className="loading-state">
          <div className="spinner"></div>
          <p>Extracting todos from your mail...</p>
        </div>
      )}

      {/* Main content */}
      {!loading && !error && (
        <>
          {viewMode === 'list' && (
            <div className="todos-list">
              {filteredTodos.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon">📝</div>
                  <h3>No todos</h3>
                  <p>Extract todos from your mail or add one yourself.</p>
                </div>
              ) : (
                filteredTodos.map((todo, index) => (
                  <div key={index} className={`todo-item ${todo.status}`}>
                    <div className="todo-checkbox">
                      <input
                        type="checkbox"
                        checked={todo.status === 'completed'}
                        onChange={(e) => 
                          updateTodoStatus(todo.id, e.target.checked ? 'completed' : 'pending')
                        }
                      />
                    </div>

                    <div className="todo-content">
                      <div className="todo-header-row">
                        <div className="todo-type">
                          <span className="type-icon">{getTypeIcon(todo.type)}</span>
                          <span className="type-label">{todo.type}</span>
                        </div>
                        <div 
                          className="todo-priority" 
                          style={{ backgroundColor: getPriorityColor(todo.priority) }}
                        >
                          {todo.priority}
                        </div>
                      </div>

                      <h3 className="todo-title">{todo.title}</h3>
                      <p className="todo-description">{todo.description}</p>

                      <div className="todo-meta">
                        <div className="todo-date">
                          📅 {formatDate(todo.date)}
                          {todo.time && <span className="todo-time"> {todo.time}</span>}
                          {/* ✅ Show days remaining until due date */}
                          {todo.date && todo.status !== 'completed' && (
                            <span 
                              style={{ 
                                color: getDueDateColor(todo.date, false),
                                fontWeight: 'bold',
                                marginLeft: '8px'
                              }}
                            >
                              {(() => {
                                const days = getDaysUntilDue(todo.date);
                                if (days === null) return '';
                                if (days < 0) return `(${Math.abs(days)} days overdue)`;
                                if (days === 0) return '(due today)';
                                return `(${days} days left)`;
                              })()}
                            </span>
                          )}
                        </div>
                        <div className="todo-source">
                          📧 {todo.source_email?.from || 'Unknown'}
                          {/* ✅ Complete all from the same email button */}
                          {todo.source_email?.from && todo.source_email.from !== 'manual' && (
                            <button
                              onClick={() => completeAllByEmail(todo.source_email.from)}
                              style={{
                                marginLeft: '8px',
                                padding: '4px 8px',
                                fontSize: '11px',
                                backgroundColor: '#4CAF50',
                                color: 'white',
                                border: 'none',
                                borderRadius: '4px',
                                cursor: 'pointer'
                              }}
                              title="Complete all todos from the same email"
                            >
                              Complete all
                            </button>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="todo-actions">
                      <button 
                        className="action-btn delete"
                        onClick={() => deleteTodo(todo.id)}
                        title="Delete todo"
                      >
                        🗑️
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* ✅ Working calendar view */}
          {viewMode === 'calendar' && (
            <div className="calendar-view">
              <div className="calendar-header">
                <button 
                  className="calendar-nav"
                  onClick={() => {
                    const prev = new Date(selectedDate);
                    prev.setMonth(prev.getMonth() - 1);
                    setSelectedDate(prev);
                  }}
                >
                  ‹
                </button>
                <h2 className="calendar-title">
                  {selectedDate.getFullYear()}-{selectedDate.getMonth() + 1}
                </h2>
                <button 
                  className="calendar-nav"
                  onClick={() => {
                    const next = new Date(selectedDate);
                    next.setMonth(next.getMonth() + 1);
                    setSelectedDate(next);
                  }}
                >
                  ›
                </button>
              </div>
              
              <div className="calendar-grid">
                {/* Weekday header */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: '1px', marginBottom: '8px' }}>
                  {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(day => (
                    <div key={day} style={{
                      textAlign: 'center',
                      fontWeight: 'bold',
                      padding: '12px',
                      color: '#64748b',
                      fontSize: '14px'
                    }}>
                      {day}
                    </div>
                  ))}
                </div>
                
                {/* Calendar dates */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: '1px' }}>
                  {calendarDays.map((day, index) => {
                    const isCurrentMonth = day.getMonth() === selectedDate.getMonth();
                    const isToday = day.toDateString() === new Date().toDateString();
                    const dayTodos = getTodosByDate(day);
                    const hasTodos = dayTodos.length > 0;
                    const hasOverdue = dayTodos.some(todo => 
                      getDaysUntilDue(todo.date) < 0 && todo.status !== 'completed'
                    );
                    
                    return (
                      <div
                        key={index}
                        style={{
                          minHeight: '80px',
                          padding: '8px',
                          backgroundColor: isCurrentMonth ? 'white' : '#f8fafc',
                          border: isToday ? '2px solid #667eea' : '1px solid #e2e8f0',
                          borderRadius: '8px',
                          cursor: 'pointer',
                          transition: 'all 0.2s ease'
                        }}
                        onMouseEnter={(e) => {
                          e.target.style.backgroundColor = '#f1f5f9';
                        }}
                        onMouseLeave={(e) => {
                          e.target.style.backgroundColor = isCurrentMonth ? 'white' : '#f8fafc';
                        }}
                      >
                        <div style={{
                          fontWeight: isToday ? 'bold' : 'normal',
                          color: isCurrentMonth ? (isToday ? '#667eea' : '#1e293b') : '#a0aec0',
                          fontSize: '14px',
                          marginBottom: '4px'
                        }}>
                          {day.getDate()}
                        </div>
                        
                        {hasTodos && (
                          <div>
                            <div style={{
                              width: '6px',
                              height: '6px',
                              borderRadius: '50%',
                              backgroundColor: hasOverdue ? '#e53e3e' : '#38a169',
                              marginBottom: '2px'
                            }}></div>
                            <div style={{
                              fontSize: '10px',
                              color: '#64748b',
                              fontWeight: '500'
                            }}>
                              {dayTodos.length}
                            </div>
                            {/* Todo preview */}
                            {dayTodos.slice(0, 2).map((todo, todoIndex) => (
                              <div key={todoIndex} style={{
                                fontSize: '9px',
                                color: todo.status === 'completed' ? '#a0aec0' : '#4a5568',
                                textDecoration: todo.status === 'completed' ? 'line-through' : 'none',
                                marginTop: '2px',
                                overflow: 'hidden',
                                textOverflow: 'ellipsis',
                                whiteSpace: 'nowrap'
                              }}>
                                {getTypeIcon(todo.type)} {todo.title.slice(0, 10)}...
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export default TodoDashboard;