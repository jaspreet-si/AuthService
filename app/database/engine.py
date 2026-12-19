from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

class DatabaseManager:
    __instance = None

    def __new__(cls):

        if cls.__instance is None:
            cls.__instance = super().__new__(cls)
        return cls.__instance  

    def __init__(self):
        #This prevents reinitializing the engine and creating another connection pool when the same instance is requested again.
        if hasattr(self,'engine'):
            return 
        self.engine = create_engine(settings.DATABASE_URL,
                                     pool_size = 10,
                                     max_overflow = 20,
                                     pool_timeout = 30,
                                     pool_recycle = 1800,
                                     echo = True)

        self.session_factory = sessionmaker(bind=self.engine,
                                            autocommit = False,
                                            autoflush = False,
                                            expire_on_commit = False)

    def get_session(self):
        return self.session_factory()

    def close_session(self, session):
        self.engine.dispose()   



db = DatabaseManager()
        