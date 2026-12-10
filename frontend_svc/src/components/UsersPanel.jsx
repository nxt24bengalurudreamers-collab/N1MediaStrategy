import { useEffect, useId, useState } from 'react';
import { api, ApiError } from '../api/client.js';
import { pick } from '../format.js';
import { ErrorAlert } from './Alert.jsx';
import DataTable, { textCol } from './DataTable.jsx';

const EMPTY_FORM = { username: '', role: 'end_user', environment_id: '', password: '' };

export default function UsersPanel({ environments }) {
  const [users, setUsers] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const base = useId();

  async function loadUsers() {
    try {
      const data = await api.adminUsers();
      setUsers(data.items ?? []);
      setLoadError(null);
    } catch (err) {
      setLoadError(err);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  function envName(id) {
    return environments.find((e) => e.environment_id === id)?.display_name ?? id ?? '—';
  }

  const userColumns = [
    textCol('username', 'Username', ['username']),
    textCol('role', 'Role', ['role']),
    {
      id: 'environment',
      header: 'Environment',
      keys: ['environment_id'],
      render: (row) => envName(pick(row, ['environment_id'])),
    },
    {
      id: 'active',
      header: 'Status',
      keys: ['is_active'],
      render: (row) => (pick(row, ['is_active']) ? 'Active' : 'Inactive'),
    },
  ];

  function setField(field) {
    return (event) => setForm((prev) => ({ ...prev, [field]: event.target.value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setFormError(null);
    setNotice(null);
    const username = form.username.trim();
    if (!username || !form.password) {
      setFormError(new ApiError('VALIDATION_FAILED', 'Enter a username and a password.'));
      return;
    }
    if (form.role === 'end_user' && !form.environment_id) {
      setFormError(new ApiError('VALIDATION_FAILED', 'An end user needs one environment.'));
      return;
    }
    const body = { username, role: form.role, password: form.password };
    if (form.environment_id) body.environment_id = form.environment_id;

    setBusy(true);
    try {
      await api.createUser(body);
      setNotice(`User ${username} created.`);
      setForm(EMPTY_FORM);
      loadUsers();
    } catch (err) {
      setFormError(err);
      setForm((prev) => ({ ...prev, password: '' }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="admin-stack">
      <section className="panel">
        <h3>Users</h3>
        <ErrorAlert error={loadError} title="Could not load users" />
        {users && <DataTable columns={userColumns} rows={users} empty="No users yet." />}
      </section>
      <section className="panel">
        <h3>Create user</h3>
        <form className="user-form" onSubmit={handleSubmit}>
          <div className="field">
            <label htmlFor={`${base}-username`}>Username</label>
            <input
              id={`${base}-username`}
              autoComplete="off"
              value={form.username}
              onChange={setField('username')}
              disabled={busy}
            />
          </div>
          <div className="field">
            <label htmlFor={`${base}-role`}>Role</label>
            <select id={`${base}-role`} value={form.role} onChange={setField('role')} disabled={busy}>
              <option value="end_user">End user</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${base}-env`}>Environment</label>
            <select
              id={`${base}-env`}
              value={form.environment_id}
              onChange={setField('environment_id')}
              disabled={busy}
            >
              <option value="">
                {form.role === 'admin' ? 'None (all active environments)' : 'Choose an environment'}
              </option>
              {environments.map((env) => (
                <option key={env.environment_id} value={env.environment_id}>
                  {env.display_name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${base}-password`}>Password</label>
            <input
              id={`${base}-password`}
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={setField('password')}
              disabled={busy}
            />
          </div>
          <div className="form-actions">
            <button type="submit" className="btn" disabled={busy}>
              Create user
            </button>
          </div>
        </form>
        <ErrorAlert error={formError} />
        {notice && (
          <p className="status-line" role="status">
            {notice}
          </p>
        )}
      </section>
    </div>
  );
}
