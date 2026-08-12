# my_plugin.py
from ares.plugins.base import ARESPlugin
from ares.tools.base import BaseTool

class MyCustomTool(BaseTool):
    name = "my-tool"
    description = "Custom security scanner"
    # ... implementation

class MyPlugin(ARESPlugin):
    name = "my-plugin"
    version = "1.0.0"
    
    def register_tools(self):
        return {"my-tool": MyCustomTool}
    
    def register_parsers(self):
        return {"my-tool": MyCustomParser}
