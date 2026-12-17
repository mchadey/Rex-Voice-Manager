import os
from sqlalchemy import create_engine, URL

engine = create_engine(URL.create("postgresql+psycopg", username="rex", password=os.environ["POSTGRES_PASSWORD"], host="db", database="rex"), pool_pre_ping=True)
