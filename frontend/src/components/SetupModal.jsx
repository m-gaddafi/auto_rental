import React, { useState, useEffect } from 'react';
import { X, UserPlus, Users, Building2, Settings2, Trash2, PlusCircle, ChevronDown, Pencil } from 'lucide-react';
import { api } from '../api';

export default function SetupModal({ isOpen, onClose, showToast, currentUser, properties, units, refreshData, onAddProperty, onAddUnit }) {
  const [activeTab, setActiveTab] = useState('users');
  const [users, setUsers] = useState([]);
  const [openUserMenuId, setOpenUserMenuId] = useState(null);
  const [editingUser, setEditingUser] = useState(null);
  
  // Create User Form State
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  
  useEffect(() => {
    if (isOpen && activeTab === 'users') {
      loadUsers();
    }
  }, [isOpen, activeTab]);

  const loadUsers = async () => {
    try {
      const res = await api.getUsers();
      setUsers(res.data);
    } catch (err) {
      showToast('Failed to load users', 'error');
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    try {
      await api.createManager({ username, email, password });
      showToast(`Manager ${username.trim()} has been created successfully`, 'success');
      setUsername('');
      setEmail('');
      setPassword('');
      loadUsers();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleEditUser = (user) => {
    setEditingUser({ id: user.id, username: user.username, email: user.email || '' });
    setOpenUserMenuId(null);
  };

  const handleSaveUser = async () => {
    if (!editingUser.username.trim()) {
      showToast('Username is required', 'error');
      return;
    }

    try {
      await api.updateUser(editingUser.id, {
        username: editingUser.username.trim(),
        email: editingUser.email.trim(),
      });
      showToast(`Manager ${editingUser.username.trim()} has been updated successfully`, 'success');
      setEditingUser(null);
      loadUsers();
    } catch (err) {
      showToast(err.message || 'Failed to update manager', 'error');
    }
  };

  const handleDeleteUser = async (user) => {
    if (!window.confirm(`Do you want to delete manager "${user.username}"?`)) return;
    try {
      await api.deleteUser(user.id);
      showToast(`Manager ${user.username} has been deleted successfully`, 'success');
      setOpenUserMenuId(null);
      setEditingUser(null);
      loadUsers();
    } catch (err) {
      showToast(err.message || 'Failed to delete manager', 'error');
    }
  };

  const handleDeleteUnit = async (unit) => {
    if (!window.confirm(`Do you want to delete unit ${unit.unit_id}?`)) return;
    try {
      await api.deleteUnit(unit.id);
      showToast(`Unit ${unit.unit_id} has been successfully deleted`, 'success');
      refreshData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeleteProperty = async (property) => {
    if (!window.confirm(`Do you want to delete property "${property.name}"? This will also delete all associated units.`)) return;
    try {
      await api.deleteProperty(property.id);
      showToast(`Property "${property.name}" has been successfully deleted`, 'success');
      refreshData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  if (!isOpen) return null;

  return (
    <div className="setup-modal-overlay" style={{
      position: 'fixed',
      top: 0, left: 0, right: 0, bottom: 0,
      background: 'rgba(0, 0, 0, 0.7)',
      backdropFilter: 'blur(4px)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 9999
    }}>
      <div className="setup-modal-shell" style={{
        background: 'var(--bg-card)',
        border: '1px solid var(--border-subtle)',
        borderRadius: 'var(--radius-lg)',
        width: 'min(100%, 900px)',
        maxWidth: 900,
        height: 'min(80vh, 760px)',
        display: 'flex',
        flexDirection: 'column',
        boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.5)'
      }}>
        <div style={{
          padding: '20px 24px',
          borderBottom: '1px solid var(--border-subtle)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{
              width: 40, height: 40,
              borderRadius: 'var(--radius-md)',
              background: 'rgba(245, 158, 11, 0.1)',
              display: 'flex', alignItems: 'center', justifyContent: 'center'
            }}>
              <Settings2 size={20} color="#fbbf24" />
            </div>
            <div>
              <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, color: '#fff' }}>Admin Setup</h2>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Manage users, units, and properties</div>
            </div>
          </div>
          <button onClick={onClose} style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <X size={24} />
          </button>
        </div>

        <div className="setup-modal-body" style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
          {/* Tabs Sidebar */}
          <div className="setup-modal-tabs" style={{
            width: 220,
            borderRight: '1px solid var(--border-subtle)',
            padding: 16,
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
            background: 'rgba(0,0,0,0.2)'
          }}>
            <button
              onClick={() => setActiveTab('users')}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                padding: '12px 16px',
                borderRadius: 'var(--radius-md)',
                background: activeTab === 'users' ? 'rgba(99, 102, 241, 0.15)' : 'transparent',
                color: activeTab === 'users' ? '#818cf8' : 'var(--text-secondary)',
                border: activeTab === 'users' ? '1px solid rgba(99, 102, 241, 0.3)' : '1px solid transparent',
                cursor: 'pointer',
                textAlign: 'left',
                fontWeight: 600
              }}
            >
              <Users size={18} /> View Users
            </button>
            <button
              onClick={() => setActiveTab('create-user')}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                padding: '12px 16px',
                borderRadius: 'var(--radius-md)',
                background: activeTab === 'create-user' ? 'rgba(99, 102, 241, 0.15)' : 'transparent',
                color: activeTab === 'create-user' ? '#818cf8' : 'var(--text-secondary)',
                border: activeTab === 'create-user' ? '1px solid rgba(99, 102, 241, 0.3)' : '1px solid transparent',
                cursor: 'pointer',
                textAlign: 'left',
                fontWeight: 600
              }}
            >
              <UserPlus size={18} /> Create User
            </button>
            <button
              onClick={() => setActiveTab('units')}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                padding: '12px 16px',
                borderRadius: 'var(--radius-md)',
                background: activeTab === 'units' ? 'rgba(99, 102, 241, 0.15)' : 'transparent',
                color: activeTab === 'units' ? '#818cf8' : 'var(--text-secondary)',
                border: activeTab === 'units' ? '1px solid rgba(99, 102, 241, 0.3)' : '1px solid transparent',
                cursor: 'pointer',
                textAlign: 'left',
                fontWeight: 600
              }}
            >
              <Building2 size={18} /> Units & Properties
            </button>
          </div>

          {/* Tab Content */}
          <div className="setup-modal-content" style={{ flex: 1, overflowY: 'auto', padding: 24, minWidth: 0 }}>
            {activeTab === 'users' && (
              <div>
                <h3 style={{ marginTop: 0, marginBottom: 20 }}>Existing Users</h3>
                <div style={{ background: 'var(--bg-app)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-subtle)', overflow: 'visible' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
                    <thead>
                      <tr style={{ background: 'rgba(255,255,255,0.03)', borderBottom: '1px solid var(--border-subtle)', textAlign: 'left' }}>
                        <th style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>ID</th>
                        <th style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>Username</th>
                        <th style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>Email</th>
                        <th style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>Role</th>
                        <th style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {users.map(u => (
                        <tr key={u.id} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                          <td style={{ padding: '12px 16px' }}>{u.id}</td>
                          <td style={{ padding: '12px 16px', fontWeight: 600, color: '#fff' }}>
                            {editingUser?.id === u.id ? (
                              <input
                                aria-label="Manager username"
                                className="form-input"
                                value={editingUser.username}
                                onChange={(event) => setEditingUser({ ...editingUser, username: event.target.value })}
                              />
                            ) : u.username}
                          </td>
                          <td style={{ padding: '12px 16px' }}>
                            {editingUser?.id === u.id ? (
                              <input
                                type="email"
                                aria-label="Manager email"
                                className="form-input"
                                value={editingUser.email}
                                onChange={(event) => setEditingUser({ ...editingUser, email: event.target.value })}
                              />
                            ) : u.email}
                          </td>
                          <td style={{ padding: '12px 16px' }}>
                            <span style={{
                              padding: '4px 8px', borderRadius: 4, fontSize: '0.75rem', fontWeight: 700,
                              background: u.role === 'admin' || u.is_superuser ? 'rgba(16, 185, 129, 0.15)' : 'rgba(99, 102, 241, 0.15)',
                              color: u.role === 'admin' || u.is_superuser ? '#34d399' : '#818cf8'
                            }}>
                              {u.role || (u.is_superuser ? 'admin' : 'user')}
                            </span>
                          </td>
                          <td style={{ padding: '12px 16px', position: 'relative' }}>
                            {editingUser?.id === u.id ? (
                              <div style={{ display: 'flex', gap: 6 }}>
                                <button type="button" className="btn btn-primary btn-sm" onClick={handleSaveUser}>Save</button>
                                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditingUser(null)}>Cancel</button>
                              </div>
                            ) : u.role === 'manager' && u.id !== currentUser?.id ? (
                              <div style={{ position: 'relative', display: 'inline-block' }}>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  aria-haspopup="menu"
                                  aria-expanded={openUserMenuId === u.id}
                                  onClick={() => setOpenUserMenuId(openUserMenuId === u.id ? null : u.id)}
                                >
                                  <span>Modify</span>
                                  <ChevronDown size={14} />
                                </button>
                                {openUserMenuId === u.id && (
                                  <div role="menu" style={{
                                    position: 'absolute',
                                    top: 'calc(100% + 4px)',
                                    right: 0,
                                    zIndex: 20,
                                    minWidth: 140,
                                    padding: 4,
                                    background: 'var(--bg-surface)',
                                    border: '1px solid var(--border-medium)',
                                    borderRadius: 'var(--radius-md)',
                                    boxShadow: 'var(--shadow-lg)'
                                  }}>
                                    <button
                                      type="button"
                                      role="menuitem"
                                      onClick={() => handleEditUser(u)}
                                      style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px', color: '#fff', background: 'transparent', border: 0, cursor: 'pointer', textAlign: 'left' }}
                                    >
                                      <Pencil size={14} /> Edit
                                    </button>
                                    <button
                                      type="button"
                                      role="menuitem"
                                      onClick={() => handleDeleteUser(u)}
                                      style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px', color: '#fb7185', background: 'transparent', border: 0, cursor: 'pointer', textAlign: 'left' }}
                                    >
                                      <Trash2 size={14} /> Delete
                                    </button>
                                  </div>
                                )}
                              </div>
                            ) : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {activeTab === 'create-user' && (
              <div style={{ maxWidth: 400 }}>
                <h3 style={{ marginTop: 0, marginBottom: 20 }}>Create New Manager</h3>
                <form onSubmit={handleCreateUser} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: 6, color: 'var(--text-secondary)' }}>Username</label>
                    <input type="text" className="form-input" required value={username} onChange={e => setUsername(e.target.value)} />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: 6, color: 'var(--text-secondary)' }}>Email</label>
                    <input type="email" className="form-input" required value={email} onChange={e => setEmail(e.target.value)} />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: 6, color: 'var(--text-secondary)' }}>Password</label>
                    <input type="password" className="form-input" required value={password} onChange={e => setPassword(e.target.value)} />
                  </div>
                  <button type="submit" className="btn btn-primary" style={{ marginTop: 10 }}>Create User</button>
                </form>
              </div>
            )}

            {activeTab === 'units' && (
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 20 }}>
                  <h3 style={{ margin: 0 }}>Properties & Units Management</h3>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button onClick={onAddProperty} className="btn btn-secondary btn-sm"><PlusCircle size={15} /> Add Property</button>
                    <button onClick={onAddUnit} className="btn btn-primary btn-sm"><PlusCircle size={15} /> Add Unit</button>
                  </div>
                </div>
                
                {properties.map(p => {
                  const propUnits = units.filter(u => Number(u.property_id ?? u.property) === Number(p.id));
                  return (
                    <div key={p.id} style={{ marginBottom: 24, border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', overflow: 'hidden' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'rgba(255,255,255,0.03)', padding: '12px 16px', borderBottom: '1px solid var(--border-subtle)' }}>
                        <div style={{ fontWeight: 700, color: '#fff', fontSize: '1.1rem' }}>{p.name}</div>
                        <button onClick={() => handleDeleteProperty(p)} className="btn btn-sm" style={{ background: 'rgba(239, 68, 68, 0.1)', color: '#ef4444', border: '1px solid rgba(239, 68, 68, 0.3)' }}>
                          <Trash2 size={14} /> Delete Property
                        </button>
                      </div>
                      <div style={{ padding: '16px' }}>
                        {propUnits.length === 0 ? (
                          <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>No units in this property.</div>
                        ) : (
                          <div className="setup-units-table-wrap"><table style={{ width: '100%', minWidth: 420, borderCollapse: 'collapse', fontSize: '0.9rem' }}>
                            <thead>
                              <tr style={{ color: 'var(--text-muted)', textAlign: 'left', borderBottom: '1px solid var(--border-subtle)' }}>
                                <th style={{ paddingBottom: 8 }}>Unit ID</th>
                                <th style={{ paddingBottom: 8 }}>Tenant</th>
                                <th style={{ paddingBottom: 8, textAlign: 'right' }}>Actions</th>
                              </tr>
                            </thead>
                            <tbody>
                              {propUnits.map(u => (
                                <tr key={u.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                                  <td style={{ padding: '10px 0', fontWeight: 600, color: '#fff' }}>{u.unit_id}</td>
                                  <td style={{ padding: '10px 0' }}>{u.tenant_name || '-'}</td>
                                  <td style={{ padding: '10px 0', textAlign: 'right' }}>
                                    <button onClick={() => handleDeleteUnit(u)} className="btn btn-sm btn-ghost setup-delete-unit" style={{ padding: '4px 8px', color: '#ef4444' }} title="Delete Unit">
                                      <Trash2 size={16} /><span>Delete</span>
                                    </button>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table></div>
                        )}
                      </div>
                    </div>
                  );
                })}

                {units.some(u => !u.property && !u.property_id) && (
                  <div className="setup-orphan-units" style={{ marginBottom: 24, border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', overflow: 'hidden' }}>
                    <div style={{ background: 'rgba(255,255,255,0.03)', padding: '12px 16px', borderBottom: '1px solid var(--border-subtle)', fontWeight: 700, color: '#fff' }}>Independent Units</div>
                    <div className="setup-units-table-wrap" style={{ padding: 16 }}>
                      <table style={{ width: '100%', minWidth: 420, borderCollapse: 'collapse', fontSize: '0.9rem' }}>
                        <thead><tr style={{ color: 'var(--text-muted)', textAlign: 'left', borderBottom: '1px solid var(--border-subtle)' }}><th style={{ paddingBottom: 8 }}>Unit ID</th><th style={{ paddingBottom: 8 }}>Tenant</th><th style={{ paddingBottom: 8, textAlign: 'right' }}>Actions</th></tr></thead>
                        <tbody>{units.filter(u => !u.property && !u.property_id).map(u => (
                          <tr key={u.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                            <td style={{ padding: '10px 0', fontWeight: 600, color: '#fff' }}>{u.unit_id}</td>
                            <td style={{ padding: '10px 0' }}>{u.tenant_name || '-'}</td>
                            <td style={{ padding: '10px 0', textAlign: 'right' }}><button onClick={() => handleDeleteUnit(u)} className="btn btn-sm btn-ghost setup-delete-unit" style={{ padding: '4px 8px', color: '#ef4444' }} title="Delete Unit"><Trash2 size={16} /><span>Delete</span></button></td>
                          </tr>
                        ))}</tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
