import sqlite3, os
paths = [os.path.join(os.path.dirname(os.path.dirname(__file__)), 'database.db'), os.path.join(os.path.dirname(os.path.dirname(__file__)), 'instance', 'database.db')]
for p in paths:
    print('\nChecking', p)
    if not os.path.exists(p):
        print('  Not found')
        continue
    con = sqlite3.connect(p)
    cur = con.cursor()
    try:
        info = cur.execute("PRAGMA table_info('user')").fetchall()
        print('  Tables:', cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
        print('  user info:', info)
    except Exception as e:
        print('  Error:', e)
    con.close()
