#!/bin/bash
# Runs once, when the MySQL volume is first created.
# Lets the app user create and drop the test databases (test_...), and nothing else.
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot <<SQL
GRANT ALL PRIVILEGES ON \`test\\_%\`.* TO '$MYSQL_USER'@'%';
SQL
