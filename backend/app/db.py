"""数据库模型"""
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, Enum
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
import enum

Base = declarative_base()


class ModuleType(enum.Enum):
    BASE = "base"       # 基础模块
    BUSINESS = "business"  # 业务模块


class Project(Base):
    """项目"""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    design_url = Column(String(512))  # 设计稿链接
    created_at = Column(DateTime, default=datetime.utcnow)

    templates = relationship("Template", back_populates="project")
    requirements = relationship("Requirement", back_populates="project")
    generations = relationship("Generation", back_populates="project")


class Template(Base):
    """代码模板"""
    __tablename__ = "templates"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    name = Column(String(255), nullable=False)
    path = Column(String(512), nullable=False)  # 模板文件路径
    type = Column(String(50))  # frontend / backend / database
    language = Column(String(50))  # java / python / vue / etc.
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="templates")
    modules = relationship("Module", back_populates="template")


class Module(Base):
    """模板中的模块"""
    __tablename__ = "modules"

    id = Column(Integer, primary_key=True)
    template_id = Column(Integer, ForeignKey("templates.id"))
    name = Column(String(255), nullable=False)
    path = Column(String(512), nullable=False)  # 文件路径
    module_type = Column(Enum(ModuleType), default=ModuleType.BASE)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    template = relationship("Template", back_populates="modules")


class Requirement(Base):
    """需求文档"""
    __tablename__ = "requirements"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    name = Column(String(255), nullable=False)
    content = Column(Text)  # 需求文档内容
    design_url = Column(String(512))
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="requirements")


class Generation(Base):
    """代码生成记录"""
    __tablename__ = "generations"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    template_id = Column(Integer, ForeignKey("templates.id"))
    requirement_id = Column(Integer, ForeignKey("requirements.id"))
    status = Column(String(50), default="pending")  # pending / running / success / failed
    output_path = Column(String(512))
    log = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)

    project = relationship("Project", back_populates="generations")


# 数据库初始化
DATABASE_URL = "sqlite+aiosqlite:///./code-gen.db"
engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session