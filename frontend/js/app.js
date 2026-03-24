const API_BASE = '/api';

const { createApp, ref, computed, onMounted } = Vue;

createApp({
    setup() {
        // 视图状态
        const currentView = ref('projects');
        const activeTab = ref('templates');
        
        // 数据
        const projects = ref([]);
        const selectedProject = ref(null);
        
        // 弹窗状态
        const showCreateProject = ref(false);
        const showUploadTemplate = ref(false);
        const showCreateRequirement = ref(false);
        
        // 新建项目表单
        const newProject = ref({ name: '', description: '' });
        
        // 上传模板表单
        const newTemplate = ref({ file: null, type: 'frontend', language: 'vue' });
        
        // 新建需求表单
        const newRequirement = ref({ name: '', content: '', design_url: '' });
        
        // 代码生成表单
        const generateForm = ref({ template_id: null, requirement_id: null });
        const generationResult = ref(null);
        
        // 加载项目列表
        const loadProjects = async () => {
            const res = await fetch(`${API_BASE}/projects`);
            projects.value = await res.json();
        };
        
        // 选择项目
        const selectProject = async (project) => {
            const res = await fetch(`${API_BASE}/projects/${project.id}`);
            selectedProject.value = await res.json();
            currentView.value = 'project-detail';
            activeTab.value = 'templates';
        };
        
        // 创建项目
        const createProject = async () => {
            await fetch(`${API_BASE}/projects`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(newProject.value)
            });
            showCreateProject.value = false;
            newProject.value = { name: '', description: '' };
            await loadProjects();
        };
        
        // 处理模板文件选择
        const handleTemplateFile = (event) => {
            newTemplate.value.file = event.target.files[0];
        };
        
        // 上传模板
        const uploadTemplate = async () => {
            const formData = new FormData();
            formData.append('file', newTemplate.value.file);
            formData.append('template_type', newTemplate.value.type);
            formData.append('language', newTemplate.value.language);
            
            await fetch(`${API_BASE}/projects/${selectedProject.value.id}/templates`, {
                method: 'POST',
                body: formData
            });
            
            showUploadTemplate.value = false;
            newTemplate.value = { file: null, type: 'frontend', language: 'vue' };
            
            // 刷新项目详情
            const res = await fetch(`${API_BASE}/projects/${selectedProject.value.id}`);
            selectedProject.value = await res.json();
        };
        
        // 更新模块类型
        const updateModuleType = async (moduleId, moduleType) => {
            await fetch(`${API_BASE}/modules/${moduleId}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ module_type: moduleType })
            });
        };
        
        // 创建需求
        const createRequirement = async () => {
            await fetch(`${API_BASE}/requirements`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    project_id: selectedProject.value.id,
                    name: newRequirement.value.name,
                    content: newRequirement.value.content,
                    design_url: newRequirement.value.design_url || null
                })
            });
            
            showCreateRequirement.value = false;
            newRequirement.value = { name: '', content: '', design_url: '' };
            
            // 刷新项目详情
            const res = await fetch(`${API_BASE}/projects/${selectedProject.value.id}`);
            selectedProject.value = await res.json();
        };
        
        // 开始生成代码
        const startGenerate = async () => {
            const res = await fetch(`${API_BASE}/generate`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    project_id: selectedProject.value.id,
                    template_id: generateForm.value.template_id,
                    requirement_id: generateForm.value.requirement_id
                })
            });
            generationResult.value = await res.json();
        };
        
        // 初始化
        onMounted(() => {
            loadProjects();
        });
        
        return {
            currentView,
            activeTab,
            projects,
            selectedProject,
            showCreateProject,
            showUploadTemplate,
            showCreateRequirement,
            newProject,
            newTemplate,
            newRequirement,
            generateForm,
            generationResult,
            loadProjects,
            selectProject,
            createProject,
            handleTemplateFile,
            uploadTemplate,
            updateModuleType,
            createRequirement,
            startGenerate
        };
    }
}).mount('#app');