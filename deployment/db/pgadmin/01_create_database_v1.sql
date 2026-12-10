-- Run in pgAdmin Query Tool, connected to the "postgres" database, as a role with CREATEDB.
-- Name rule: <base>_<version>. For V2 use media_engine_v2.
-- If the application role should own the database, use the OWNER line below and remove the first statement.

CREATE DATABASE media_engine_v1 ENCODING 'UTF8' TEMPLATE template0;

-- CREATE DATABASE media_engine_v1 OWNER media_app ENCODING 'UTF8' TEMPLATE template0;
