"""主程序"""
import os
import sys
import zipfile
import shutil
from pathlib import Path

# 添加当前目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import (
    init_db, async_session, Project, Template, Module, 
    Requirement, Generation, ModuleType
)

app = FastAPI(title="代码生成系统", version="1.0.0")

# 数据目录
DATA_DIR = Path("/root/private_data/openclaw/workspace/code-gen/data")
TEMPLATES_DIR = DATA_DIR / "templates"
OUTPUT_DIR = DATA_DIR / "output"

TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============ Pydantic 模型 ============

class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None


class ProjectResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    design_url: Optional[str]
    created_at: str

    class Config:
        from_attributes = True


class ModuleUpdate(BaseModel):
    module_type: str  # "base" 或 "business"


class RequirementCreate(BaseModel):
    project_id: int
    name: str
    content: str
    design_url: Optional[str] = None


class GenerateRequest(BaseModel):
    project_id: int
    template_id: int
    requirement_id: int


# ============ 项目 API ============

@app.on_event("startup")
async def startup():
    await init_db()


@app.get("/api/projects", response_model=List[ProjectResponse])
async def list_projects():
    async with async_session() as session:
        result = await session.execute(select(Project).order_by(Project.created_at.desc()))
        projects = result.scalars().all()
        return [
            ProjectResponse(
                id=p.id,
                name=p.name,
                description=p.description,
                design_url=p.design_url,
                created_at=p.created_at.isoformat()
            )
            for p in projects
        ]


@app.post("/api/projects", response_model=ProjectResponse)
async def create_project(project: ProjectCreate):
    async with async_session() as session:
        new_project = Project(name=project.name, description=project.description)
        session.add(new_project)
        await session.commit()
        await session.refresh(new_project)
        return ProjectResponse(
            id=new_project.id,
            name=new_project.name,
            description=new_project.description,
            design_url=new_project.design_url,
            created_at=new_project.created_at.isoformat()
        )


@app.get("/api/projects/{project_id}")
async def get_project(project_id: int):
    async with async_session() as session:
        result = await session.execute(
            select(Project).options(
                selectinload(Project.templates).selectinload(Template.modules),
                selectinload(Project.requirements)
            ).where(Project.id == project_id)
        )
        project = result.scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        return {
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "design_url": project.design_url,
            "templates": [
                {
                    "id": t.id,
                    "name": t.name,
                    "type": t.type,
                    "language": t.language,
                    "modules": [
                        {
                            "id": m.id,
                            "name": m.name,
                            "path": m.path,
                            "module_type": m.module_type.value
                        }
                        for m in t.modules
                    ]
                }
                for t in project.templates
            ],
            "requirements": [
                {
                    "id": r.id,
                    "name": r.name,
                    "content": r.content,
                    "design_url": r.design_url
                }
                for r in project.requirements
            ]
        }


# ============ 模板 API ============

def scan_directory_structure(base_path: Path, prefix: str = "") -> List[dict]:
    """扫描目录结构，返回模块列表"""
    modules = []
    
    # 跳过常见的不需要作为模板的文件/目录
    skip_patterns = {'.git', 'node_modules', '__pycache__', '.idea', 'target', 'dist', 'build', '.venv', 'venv'}
    
    for item in sorted(base_path.iterdir()):
        if item.name in skip_patterns or item.name.startswith('.'):
            continue
            
        relative_path = item.relative_to(base_path)
        modules.append({
            "name": item.name,
            "path": str(relative_path),
            "is_dir": item.is_dir()
        })
        
        if item.is_dir():
            modules.extend(scan_directory_structure(item, prefix))
    
    return modules


@app.post("/api/projects/{project_id}/templates")
async def upload_template(
    project_id: int,
    file: UploadFile = File(...),
    template_type: str = Form(...),
    language: str = Form(...)
):
    """上传模板并自动解析模块"""
    async with async_session() as session:
        # 检查项目是否存在
        result = await session.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 保存上传的模板文件
        template_dir = TEMPLATES_DIR / f"project_{project_id}" / file.filename.replace(".zip", "")
        template_dir.mkdir(parents=True, exist_ok=True)
        
        # 解压文件
        content = await file.read()
        zip_path = template_dir.parent / f"{file.filename}.zip"
        with open(zip_path, "wb") as f:
            f.write(content)
        
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(template_dir)
        
        # 删除 zip 文件
        zip_path.unlink()
        
        # 创建模板记录
        new_template = Template(
            project_id=project_id,
            name=file.filename.replace(".zip", ""),
            path=str(template_dir),
            type=template_type,
            language=language
        )
        session.add(new_template)
        await session.commit()
        await session.refresh(new_template)
        
        # 自动扫描模块
        modules = scan_directory_structure(template_dir)
        for m in modules:
            new_module = Module(
                template_id=new_template.id,
                name=m["name"],
                path=m["path"],
                module_type=ModuleType.BASE  # 默认基础模块
            )
            session.add(new_module)
        
        await session.commit()
        
        return {
            "id": new_template.id,
            "name": new_template.name,
            "type": new_template.type,
            "language": new_template.language,
            "modules_count": len(modules)
        }


@app.patch("/api/modules/{module_id}")
async def update_module(module_id: int, data: ModuleUpdate):
    """更新模块类型（标注业务模块/基础模块）"""
    async with async_session() as session:
        result = await session.execute(select(Module).where(Module.id == module_id))
        module = result.scalar_one_or_none()
        if not module:
            raise HTTPException(status_code=404, detail="模块不存在")
        
        module.module_type = ModuleType.BASE if data.module_type == "base" else ModuleType.BUSINESS
        await session.commit()
        
        return {"id": module.id, "module_type": module.module_type.value}


# ============ 需求 API ============

@app.post("/api/requirements")
async def create_requirement(req: RequirementCreate):
    """创建需求文档"""
    async with async_session() as session:
        new_req = Requirement(
            project_id=req.project_id,
            name=req.name,
            content=req.content,
            design_url=req.design_url
        )
        session.add(new_req)
        await session.commit()
        await session.refresh(new_req)
        
        return {
            "id": new_req.id,
            "name": new_req.name,
            "content": new_req.content,
            "design_url": new_req.design_url
        }


# ============ 代码生成 API ============

@app.post("/api/generate")
async def generate_code(req: GenerateRequest):
    """触发代码生成"""
    async with async_session() as session:
        # 获取项目、模板、需求信息
        result = await session.execute(
            select(Project).options(
                selectinload(Project.templates).selectinload(Template.modules),
                selectinload(Project.requirements)
            ).where(Project.id == req.project_id)
        )
        project = result.scalar_one_or_none()
        
        result = await session.execute(select(Template).where(Template.id == req.template_id))
        template = result.scalar_one_or_none()
        
        result = await session.execute(select(Requirement).where(Requirement.id == req.requirement_id))
        requirement = result.scalar_one_or_none()
        
        if not all([project, template, requirement]):
            raise HTTPException(status_code=404, detail="项目/模板/需求不存在")
        
        # 创建生成记录
        generation = Generation(
            project_id=req.project_id,
            template_id=req.template_id,
            requirement_id=req.requirement_id,
            status="pending"
        )
        session.add(generation)
        await session.commit()
        
        # TODO: 这里需要调用 AI 来生成代码
        # 暂时返回待处理状态
        
        return {
            "id": generation.id,
            "status": generation.status,
            "message": "代码生成任务已创建，请等待处理"
        }


# ============ 下载 API ============

@app.get("/api/generations/{generation_id}/download")
async def download_generation(generation_id: int):
    """下载生成的代码"""
    async with async_session() as session:
        result = await session.execute(select(Generation).where(Generation.id == generation_id))
        generation = result.scalar_one_or_none()
        
        if not generation:
            raise HTTPException(status_code=404, detail="生成记录不存在")
        
        if not generation.output_path or not Path(generation.output_path).exists():
            raise HTTPException(status_code=404, detail="生成文件不存在")
        
        return FileResponse(
            generation.output_path,
            media_type="application/zip",
            filename=f"generated_{generation_id}.zip"
        )


# ============ 静态文件 ============

# 挂载前端静态文件
frontend_path = Path("/root/private_data/openclaw/workspace/code-gen/frontend")
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)