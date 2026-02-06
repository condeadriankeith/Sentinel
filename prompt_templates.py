"""
Prompt Templates for Project Sentinel
Pre-defined command templates for common operations.
"""
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class PromptTemplate:
    """A pre-defined prompt template."""
    name: str
    description: str
    prompt: str
    category: str
    icon: str = "⚡"  # Default icon


# System & Diagnostics Templates
SYSTEM_TEMPLATES = [
    PromptTemplate(
        name="System Health Check",
        description="Get a comprehensive overview of system status",
        prompt="Check the current system health: CPU usage, memory usage, disk space, and report any issues or warnings.",
        category="System",
        icon="💻"
    ),
    PromptTemplate(
        name="Process Monitor",
        description="Show top resource-consuming processes",
        prompt="Show me the top 10 processes consuming the most CPU and memory right now.",
        category="System",
        icon="📊"
    ),
    PromptTemplate(
        name="Disk Usage Analysis",
        description="Analyze disk usage across drives",
        prompt="Analyze disk usage on all available drives and report which ones are running low on space.",
        category="System",
        icon="💾"
    ),
]

# Sandbox & File Templates
FILE_TEMPLATES = [
    PromptTemplate(
        name="Clean Sandbox",
        description="Remove all files from the sandbox directory",
        prompt="Clean up the Sentinel_Sandbox directory by listing its contents first, then removing all files and subdirectories inside it.",
        category="Files",
        icon="🧹"
    ),
    PromptTemplate(
        name="List Sandbox Contents",
        description="Show what's in the sandbox",
        prompt="List all files and folders in the Sentinel_Sandbox directory with their sizes.",
        category="Files",
        icon="📁"
    ),
    PromptTemplate(
        name="Create Project Structure",
        description="Set up a basic project folder structure",
        prompt="In the Sentinel_Sandbox, create a basic project structure with folders: src, docs, tests, and data. Also create a README.md with a placeholder title.",
        category="Files",
        icon="📂"
    ),
]

# Productivity Templates
PRODUCTIVITY_TEMPLATES = [
    PromptTemplate(
        name="Quick Note",
        description="Create a timestamped note file",
        prompt="Create a new note file in Sentinel_Sandbox/notes/ with today's date as the filename and a header ready for me to fill in.",
        category="Productivity",
        icon="📝"
    ),
    PromptTemplate(
        name="Daily Summary",
        description="Generate a daily activity summary",
        prompt="Create a daily summary document in Sentinel_Sandbox with the current date, time, system uptime, and a section for notes.",
        category="Productivity",
        icon="📅"
    ),
    PromptTemplate(
        name="Todo List",
        description="Create or update a todo list",
        prompt="Create a todo.txt file in Sentinel_Sandbox if it doesn't exist, or show me its current contents if it does.",
        category="Productivity", 
        icon="✅"
    ),
]

# Development Templates
DEV_TEMPLATES = [
    PromptTemplate(
        name="Python Boilerplate",
        description="Create a basic Python script template",
        prompt="Create a new Python script in Sentinel_Sandbox/scripts/ with proper docstring, argument parsing template, and a main() function.",
        category="Development",
        icon="🐍"
    ),
    PromptTemplate(
        name="JSON Config Template",
        description="Create a configuration file template",
        prompt="Create a config.json template in Sentinel_Sandbox with common settings structure: name, version, settings object, and enabled flag.",
        category="Development",
        icon="⚙️"
    ),
]

# All templates combined
ALL_TEMPLATES: List[PromptTemplate] = (
    SYSTEM_TEMPLATES + 
    FILE_TEMPLATES + 
    PRODUCTIVITY_TEMPLATES + 
    DEV_TEMPLATES
)


def get_templates_by_category(category: str) -> List[PromptTemplate]:
    """Get all templates in a specific category."""
    return [t for t in ALL_TEMPLATES if t.category.lower() == category.lower()]


def get_all_categories() -> List[str]:
    """Get list of all unique categories."""
    return list(set(t.category for t in ALL_TEMPLATES))


def get_template_by_name(name: str) -> Optional[PromptTemplate]:
    """Find a template by its exact name."""
    for template in ALL_TEMPLATES:
        if template.name.lower() == name.lower():
            return template
    return None


def search_templates(query: str) -> List[PromptTemplate]:
    """Search templates by name or description."""
    query_lower = query.lower()
    results = []
    for template in ALL_TEMPLATES:
        if (query_lower in template.name.lower() or 
            query_lower in template.description.lower() or
            query_lower in template.prompt.lower()):
            results.append(template)
    return results
