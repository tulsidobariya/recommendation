import pymysql

pymysql.version_info = (2, 2, 7, "final", 0)  # Django checks this version number
pymysql.install_as_MySQLdb()