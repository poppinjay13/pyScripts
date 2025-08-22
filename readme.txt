# 1. Install required Python packages for SQL Server
pip install shapely requests pyodbc

# Alternative if you're using conda:
# conda install shapely requests pyodbc

# 2. If you encounter issues with Shapely on Windows, try:
pip install shapely --no-binary shapely

# 3. For better performance with large datasets, also install:
pip install geopandas

# 4. Check installed ODBC drivers (Windows):
python -c "import pyodbc; print('Available drivers:', pyodbc.drivers())"

# 5. Test SQL Server connection (replace with your credentials):
python -c "
import pyodbc
try:
    conn_str = '''
    DRIVER={ODBC Driver 17 for SQL Server};
    SERVER=localhost,1433;
    DATABASE=your_database_name;
    UID=your_username;
    PWD=your_password;
    Connection Timeout=30;
    TrustServerCertificate=yes;
    '''
    connection = pyodbc.connect(conn_str)
    print('SQL Server connection successful!')
    connection.close()
except Exception as e:
    print(f'Connection failed: {e}')
"

# 6. For Windows Authentication (no username/password):
python -c "
import pyodbc
try:
    conn_str = '''
    DRIVER={ODBC Driver 17 for SQL Server};
    SERVER=localhost;
    DATABASE=your_database_name;
    Trusted_Connection=yes;
    Connection Timeout=30;
    '''
    connection = pyodbc.connect(conn_str)
    print('Windows Authentication successful!')
    connection.close()
except Exception as e:
    print(f'Connection failed: {e}')
"

# 7. Install SQL Server ODBC Driver (if not installed):
# Download from: https://docs.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server

# 8. Run the validation script
python coordinate_validator.py

# 9. If you get "forcibly closed" errors, try with connection pooling:
python -c "
# Test with shorter timeout and retry logic
import pyodbc
import time
for attempt in range(3):
    try:
        conn_str = '''
        DRIVER={ODBC Driver 17 for SQL Server};
        SERVER=localhost;
        DATABASE=your_db;
        UID=your_user;
        PWD=your_pass;
        Connection Timeout=15;
        Command Timeout=15;
        '''
        conn = pyodbc.connect(conn_str)
        print(f'Attempt {attempt + 1}: Success!')
        conn.close()
        break
    except Exception as e:
        print(f'Attempt {attempt + 1} failed: {e}')
        time.sleep(2)
"

# 10. Check if all packages are installed:
python -c "
import shapely
import requests  
import pyodbc
print('All packages installed successfully!')
print(f'PyODBC version: {pyodbc.version}')
print(f'Available SQL Server drivers: {[d for d in pyodbc.drivers() if \"SQL Server\" in d]}')
"