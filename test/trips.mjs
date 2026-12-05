// Separate groups: a trip is its own group with its own people and entries; flatmates never see it.
import { call, ok, newFlat, balances } from './lib.mjs';

const { token: flatAdmin, me: flat } = await newFlat('Asha');
ok(flat.flat.kind === 'flat', 'a group is a flat by default');
const ben = (await call(null, 'POST', '/api/join', { code: flat.flat.invite_code, name: 'Ben' })).d.token;
await call(flatAdmin, 'POST', `/api/members/${(await call(flatAdmin, 'GET', '/api/me')).d.members.find(m => m.status === 'pending').id}/approve`, {});
await call(flatAdmin, 'POST', '/api/expenses', { amount: '600', description: 'Groceries', paidBy: flat.me.id, split: [flat.me.id, (await call(ben, 'GET', '/api/me')).d.me.id] });

// Asha starts a trip: a new group with its own login.
const tr = await call(null, 'POST', '/api/flats', { flat: 'Goa trip', name: 'Asha', kind: 'trip' });
const trip = tr.d.token;
let tv = (await call(trip, 'GET', '/api/me')).d;
ok(tv.flat.kind === 'trip' && tv.flat.name === 'Goa trip' && tv.me.role === 'admin', 'trip is created with its own admin login');
ok(tv.flat.invite_code !== flat.flat.invite_code && tv.expenses.length === 0 && tv.members.length === 1, 'trip has its own code, no flat entries, only its creator');

// Friends added by name split straight away.
const k = (await call(trip, 'POST', '/api/people', { name: 'Kabir' })).d;
const r = (await call(trip, 'POST', '/api/people', { name: 'Riya' })).d;
ok(k.id && r.id, 'anyone in the group can add friends by name');
ok((await call(trip, 'POST', '/api/people', { name: 'kabir' })).s === 409, 'no duplicate names');
ok((await call(trip, 'POST', '/api/people', { name: ' ' })).s === 400, 'a name is required');
await call(trip, 'POST', '/api/expenses', { amount: '3000', description: 'Villa', paidBy: tv.me.id, split: [tv.me.id, k.id, r.id] });
await call(trip, 'POST', '/api/expenses', { amount: '900', description: 'Scooters', paidBy: k.id, split: [tv.me.id, k.id, r.id] });
tv = (await call(trip, 'GET', '/api/me')).d;
const bal = balances(tv);
ok(bal.Asha === 1700 && bal.Kabir === -400 && bal.Riya === -1300, 'trip balances are right');

// Flatmates see nothing of the trip, and a flat login can't touch trip entries.
const fv = (await call(ben, 'GET', '/api/me')).d;
ok(!fv.members.some(m => m.name === 'Kabir' || m.name === 'Riya') && !fv.expenses.some(e => e.description === 'Villa'), 'flatmates never see the trip');
ok((await call(ben, 'POST', '/api/expenses', { amount: '10', paidBy: k.id, split: [k.id] })).s === 400
  && !(await call(trip, 'GET', '/api/me')).d.expenses.some(e => e.amount === 1000), "a flat login can't add to the trip");
ok((await call(ben, 'DELETE', `/api/expenses/${tv.expenses[0].id}`)).s === 403, "a flat login can't delete trip entries");

// Kabir joins later with the code and is linked to his placeholder, keeping his balance.
const kab = (await call(null, 'POST', '/api/join', { code: tv.flat.invite_code, name: 'Kabir' })).d.token;
const pend = (await call(trip, 'GET', '/api/me')).d.members.find(m => m.status === 'pending');
ok((await call(trip, 'POST', `/api/members/${pend.id}/approve`, { as: k.id })).d.linked === 'Kabir', 'admin links the joiner to the name added earlier');
const kv = (await call(kab, 'GET', '/api/me')).d;
ok(kv.me.id === k.id && balances(kv).Kabir === -400, 'joiner keeps their trip balance');

// Riya gets a login link without joining.
const rl = (await call(trip, 'POST', `/api/members/${r.id}/relogin`)).d.token;
const rv = (await call(rl, 'GET', '/api/me')).d;
ok(rv.me.id === r.id && rv.me.status === 'approved' && rv.me.tg_code, 'admin can send a login link to someone added by name');
ok((await call(kab, 'POST', `/api/members/${r.id}/relogin`)).s === 403, 'only the admin can make login links');

// Guests can't add people.
const g = (await call(flatAdmin, 'POST', '/api/guests', { name: 'Neha' })).d.token;
ok((await call(g, 'POST', '/api/people', { name: 'Plus one' })).s === 403, "guests can't add people");
