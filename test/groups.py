# Several groups on one device: start a trip from inside a flat, add friends by name, switch between groups,
# keep offline entries in their own group, remove one group, and upgrade an old single sign-in.
#   BASE=http://localhost:8787 python3 test/groups.py [screenshot dir]
import json, os, sys
from playwright.sync_api import sync_playwright

B = os.environ.get('BASE', 'http://localhost:8787')
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0
def ok(c, m):
    global fails
    print(('PASS ' if c else 'FAIL ') + m); fails += 0 if c else 1
def shot(p, name):
    if SHOTS: p.wait_for_timeout(900); p.screenshot(path=os.path.join(SHOTS, name + '.png'))
def toast_gone(p): p.wait_for_selector('.toast', state='detached', timeout=6000)

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, service_workers='block')
    p = ctx.new_page(); errors = []; p.on('pageerror', lambda e: errors.append(str(e)))
    ls = lambda k: p.evaluate(f'JSON.parse(localStorage.getItem({json.dumps(k)}))')

    # A flat with one expense.
    p.goto(B + '/'); p.click('text=Start a group')
    ok(p.locator('[data-group=kind] .chip.on').inner_text().strip().endswith('Flat'), 'landing defaults to a flat')
    p.fill('#n-flat', 'Flat 7B'); p.fill('#n-name', 'Asha'); p.click('button:has-text("Create")'); p.wait_for_selector('.hero')
    p.click('.fab'); p.fill('#a-amt', '600'); p.fill('#a-desc', 'Groceries'); p.click('[data-save]'); p.wait_for_selector('text=Up to date')
    flat_tok = ls('is_token')

    # Start a trip from the switcher.
    p.click('.top .ttl'); p.wait_for_selector('.sheet h3:has-text("Your groups")')
    ok(p.locator('.sheet [data-a=group-go]').count() == 1, 'switcher lists the flat')
    p.click('text=Start a trip or group'); p.wait_for_selector('.sheet h3:has-text("New group")')
    ok(p.locator('.sheet [data-group=kind] .chip.on').inner_text().strip().endswith('Trip'), 'new group from inside the app defaults to a trip')
    ok(p.input_value('#n-name') == 'Asha', 'your name is filled in')
    p.fill('#n-flat', 'Goa trip'); p.click('.sheet button:has-text("Create")')
    p.wait_for_selector('.top h1:has-text("Goa trip")'); p.wait_for_selector('.sec h2:has-text("People")')
    trip_tok = ls('is_token')
    ok(trip_tok != flat_tok, 'the trip has its own login')
    nav = p.locator('.nav').inner_text()
    ok('Monthly' not in nav and 'Trip' in nav, 'trips have no Monthly tab and a Trip tab')
    ok(p.locator('text=Guests').count() == 0, 'trips have no guest section')

    for name in ['Kabir', 'Riya']:
        toast_gone(p)
        p.click('text=Add by name'); p.fill('#p-name', name); p.click('.sheet button:has-text("Add")'); p.wait_for_selector(f'.toast:has-text("{name} added")')
    ok(p.locator('.badge:has-text("not joined yet")').count() == 2, 'friends added by name show as not joined yet')
    toast_gone(p); shot(p, 'trip-people')

    p.click('[data-t=home]'); p.click('.fab'); p.fill('#a-amt', '3000'); p.fill('#a-desc', 'Villa')
    ok(p.locator('.sheet [data-group=split] .chip.on').count() == 3, 'a trip expense splits between everyone on the trip')
    p.click('[data-save]'); p.wait_for_selector('text=Up to date'); p.wait_for_selector('.hero .big:has-text("2,000")')
    ok('3 people' in p.locator('.hero').inner_text(), 'hero counts people on the trip')

    # Switch back to the flat: none of the trip is there.
    p.click('.top .ttl'); p.wait_for_selector('.sheet [data-a=group-go] >> nth=1')
    rows = p.locator('.sheet [data-a=group-go]').all_inner_texts()
    ok(any('Goa trip' in r and 'get back' in r for r in rows) and any('Flat 7B' in r for r in rows), 'switcher shows both groups with your balance')
    shot(p, 'switcher')
    p.click('.sheet [data-a=group-go]:has-text("Flat 7B")'); p.wait_for_selector('.top h1:has-text("Flat 7B")')
    p.wait_for_selector('text=Groceries')
    ok(p.locator('text=Villa').count() == 0 and 'Monthly' in p.locator('.nav').inner_text(), 'the flat shows none of the trip')

    # Offline: an entry made in the trip stays in the trip, even if you switch away before it syncs.
    p.click('.top .ttl'); p.click('.sheet [data-a=group-go]:has-text("Goa trip")'); p.wait_for_selector('.top h1:has-text("Goa trip")'); p.wait_for_selector('text=Villa')
    ctx.set_offline(True); p.evaluate("dispatchEvent(new Event('offline'))")
    p.click('.fab'); p.fill('#a-amt', '450'); p.fill('#a-desc', 'Scooters'); p.click('[data-save]'); p.wait_for_selector('text=Scooters')
    p.click('.top .ttl'); p.click('.sheet [data-a=group-go]:has-text("Flat 7B")'); p.wait_for_selector('.top h1:has-text("Flat 7B")')
    ok(p.locator('text=Scooters').count() == 0, 'a queued trip entry does not show in the flat')
    ctx.set_offline(False); p.evaluate("dispatchEvent(new Event('online'))"); p.wait_for_selector('text=Up to date')
    trip = p.evaluate(f"fetch('/api/me',{{headers:{{authorization:'Bearer {trip_tok}'}}}}).then(r=>r.json())")
    flat = p.evaluate(f"fetch('/api/me',{{headers:{{authorization:'Bearer {flat_tok}'}}}}).then(r=>r.json())")
    ok(any(e['description'] == 'Scooters' for e in trip['expenses']) and not any(e['description'] == 'Scooters' for e in flat['expenses']),
       'the offline entry synced into the trip, not the flat')

    # An invite link opened while signed in offers to join, keeping the current group.
    p.goto(B + '/?code=ABC123'); p.wait_for_selector('.sheet h3:has-text("Join a group")')
    ok(p.input_value('#j-code') == 'ABC123' and p.input_value('#j-name') == 'Asha', 'invite link opens Join with the code and your name')
    p.keyboard.press('Escape'); p.click('.scrim', position={'x': 10, 'y': 10}); p.wait_for_selector('.sheet', state='detached')

    # Remove the trip from this device: the flat stays.
    p.click('.top .ttl'); p.click('.sheet [data-a=group-go]:has-text("Goa trip")'); p.wait_for_selector('.top h1:has-text("Goa trip")')
    p.click('[data-t=flat]'); p.click('text=Remove from this device'); p.click('.ask [data-r="1"]')
    p.wait_for_selector('.top h1:has-text("Flat 7B")')
    ok(len(ls('is_groups')) == 1 and ls('is_token') == flat_tok, 'removing the trip leaves the flat signed in')
    p.click('[data-t=flat]'); ok(p.locator('button:has-text("Sign out")').count() == 1, 'with one group left, the button says Sign out again')

    # Upgrade: an old single sign-in (is_token + is_cache, no list) opens as before and becomes a list of one.
    ctx2 = br.new_context(viewport={'width': 390, 'height': 844}, service_workers='block'); p2 = ctx2.new_page(); p2.on('pageerror', lambda e: errors.append(str(e)))
    p2.goto(B + '/'); p2.evaluate(f"localStorage.setItem('is_token', JSON.stringify('{flat_tok}')); localStorage.setItem('is_cache', JSON.stringify({json.dumps(flat)}))")
    p2.route('**/api/me', lambda r: r.abort('internetdisconnected')); p2.reload(); p2.wait_for_selector('.top h1:has-text("Flat 7B")')
    ok(p2.locator('text=Groceries').count() == 1, 'upgraded device opens from cache, even offline')
    g = p2.evaluate("JSON.parse(localStorage.getItem('is_groups'))")
    ok(len(g) == 1 and g[0]['t'] == flat_tok and g[0]['name'] == 'Flat 7B', 'old sign-in becomes a list of one group')
    ctx2.close()

    ok(not errors, f'no JS errors {errors}')
    br.close()
sys.exit(1 if fails else 0)
