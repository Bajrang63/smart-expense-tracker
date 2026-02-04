import sqlite3, os
p = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'instance', 'database.db')
print('DB path:', p)
con = sqlite3.connect(p)
cur = con.cursor()
info = cur.execute("PRAGMA table_info('user')").fetchall()
print('Before:', info)
cols = [r[1] for r in info]
if 'monthly_budget' in cols:
    print('monthly_budget column already exists.')
else:
    try:
        cur.execute("ALTER TABLE user ADD COLUMN monthly_budget FLOAT DEFAULT 0.0")
        con.commit()
        print('Added monthly_budget column.')
    except Exception as e:
        print('Failed to add column:', e)
info2 = cur.execute("PRAGMA table_info('user')").fetchall()
print('After:', info2)
con.close()
