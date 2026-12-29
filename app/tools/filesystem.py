"""File System Operations Tools for MCP Protocol

This module provides MCP (Model Context Protocol) tools for reading and writing
files on the user's local file system. These tools enable access to read files,
write files, list directories, and perform various file operations.
"""
import os
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from app.tools.base import BaseTool


def _check_path(path: str) -> str | None:
    """Return an error message if the path is outside the allowed folder.

    The fence is on when the MCP_FS_ROOT environment variable is set.
    Paths are resolved first, so ".." tricks and symlinks cannot escape it.
    """
    root = os.environ.get("MCP_FS_ROOT")
    if not root:
        return None
    try:
        resolved = Path(path).resolve()
        allowed = Path(root).resolve()
    except Exception as e:
        return f"Invalid path: {e}"
    if resolved == allowed or allowed in resolved.parents:
        return None
    return f"Path is outside the allowed folder: {path}"


def _blocked(*paths: str) -> dict[str, Any] | None:
    """Return a failure result if any path is outside the allowed folder."""
    for path in paths:
        error = _check_path(path)
        if error:
            return {"success": False, "error": error, "path": path}
    return None


# ============================================================================
# Read Operations
# ============================================================================

class ReadFileInput(BaseModel):
    """Input schema for reading a file."""
    path: str = Field(..., description="Absolute path to the file to read")


class ReadFileTool(BaseTool):
    name = "read_file"
    description = "Read the contents of a file and return it as text."
    input_schema = ReadFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Read a file and return its contents."""
        file_path = input["path"]
        blocked = _blocked(file_path)
        if blocked:
            return blocked

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            return {
                "success": True,
                "content": content,
                "path": file_path,
                "exists": True
            }
        except FileNotFoundError:
            return {
                "success": False,
                "error": f"File not found: {file_path}",
                "path": file_path,
                "exists": False
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": file_path
            }


class ReadMultipleFilesInput(BaseModel):
    """Input schema for reading multiple files."""
    paths: list[str] = Field(..., description="List of absolute paths to read")


class ReadMultipleFilesTool(BaseTool):
    name = "read_multiple_files"
    description = "Read the contents of multiple files and return them as a dictionary."
    input_schema = ReadMultipleFilesInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Read multiple files and return their contents."""
        paths = input["paths"]
        
        results = {}
        success_count = 0
        
        for path in paths:
            outside = _check_path(path)
            if outside:
                results[path] = {"success": False, "error": outside, "exists": False}
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                
                results[path] = {
                    "success": True,
                    "content": content,
                    "exists": True
                }
                success_count += 1
            except Exception as e:
                results[path] = {
                    "success": False,
                    "error": str(e),
                    "exists": False
                }
        
        return {
            "success": True,
            "results": results,
            "summary": {
                "total_files": len(paths),
                "successful": success_count,
                "failed": len(paths) - success_count
            }
        }


class ListDirectoryInput(BaseModel):
    """Input schema for listing directory contents."""
    path: str = Field(..., description="Absolute path to the directory")
    recursive: bool = Field(default=False, description="Whether to list contents recursively")
    max_depth: int | None = Field(default=None, description="Maximum recursion depth (only used with recursive=true)")


class ListDirectoryTool(BaseTool):
    name = "list_directory"
    description = "List the contents of a directory. Optionally can be done recursively."
    input_schema = ListDirectoryInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """List directory contents."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        recursive = input.get("recursive", False)
        max_depth = input.get("max_depth")
        
        try:
            dir_path = Path(path)
            
            if not dir_path.exists():
                return {
                    "success": False,
                    "error": f"Directory does not exist: {path}",
                    "exists": False
                }
            
            if not dir_path.is_dir():
                return {
                    "success": False,
                    "error": f"Not a directory: {path}",
                    "exists": True
                }
            
            # Get immediate contents or recursive contents
            if recursive:
                depth_limit = max_depth if max_depth is not None else 10
                result = []
                dirs_to_visit = [(0, dir_path)]  # (depth, path)

                while dirs_to_visit:
                    depth, current_dir = dirs_to_visit.pop(0)

                    if depth >= depth_limit:
                        continue

                    try:
                        items = sorted(current_dir.iterdir())
                    except PermissionError:
                        result.append({
                            "path": str(current_dir.relative_to(path)),
                            "type": "directory",
                            "error": "Permission denied"
                        })
                        continue

                    for item in items:
                        is_dir = item.is_dir()
                        stat = item.stat()
                        result.append({
                            "path": str(item.relative_to(path)),
                            "type": "directory" if is_dir else "file",
                            "size": None if is_dir else stat.st_size,
                            "last_modified": str(stat.st_mtime)
                        })
                        if is_dir:
                            dirs_to_visit.append((depth + 1, item))
                return {"success": True, "items": result}
            else:
                try:
                    items = list(dir_path.iterdir())
                    
                    # Distinguish between files and directories
                    files = [item for item in items if not item.is_dir()]
                    directories = [item for item in items if item.is_dir()]
                    
                    result = []
                    for item in items:
                        try:
                            stat = item.stat()
                            
                            if item.is_file():
                                result.append({
                                    "path": str(item.relative_to(path)),
                                    "type": "file",
                                    "size": stat.st_size,
                                    "last_modified": str(stat.st_mtime)
                                })
                            else:
                                result.append({
                                    "path": str(item.relative_to(path)),
                                    "type": "directory",
                                    "size": None,
                                    "last_modified": str(stat.st_mtime)
                                })
                        except Exception as e:
                            result.append({
                                "path": str(item.relative_to(path)),
                                "type": item.is_file(),
                                "error": str(e)
                            })
                    
                    return {"success": True, "items": result}
                except PermissionError:
                    return {
                        "success": False,
                        "error": "Permission denied to access directory",
                        "path": path
                    }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


# ============================================================================
# Write Operations
# ============================================================================

class WriteFileInput(BaseModel):
    """Input schema for writing a file."""
    path: str = Field(..., description="Absolute path where to write the file")
    content: str = Field(..., description="Content to write to the file")
    mode: str = Field(default="w", description="File open mode ('w' or 'a')")


class WriteFileTool(BaseTool):
    name = "write_file"
    description = "Write content to a file. Use with mode='a' to append to existing files."
    input_schema = WriteFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Write content to a file."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        content = input["content"]
        mode = input.get("mode", "w")
        if mode not in ("w", "a"):
            return {"success": False, "error": f"Invalid mode '{mode}'. Use 'w' or 'a'.", "path": path}

        try:
            with open(path, mode, encoding="utf-8") as f:
                f.write(content)
            
            # Get file size after writing
            stat = os.stat(path)
            
            return {
                "success": True,
                "path": path,
                "size_bytes": stat.st_size,
                "bytes_written": len(content)
            }
        except PermissionError:
            return {
                "success": False,
                "error": f"Permission denied to write to: {path}",
                "path": path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


class AppendFileInput(BaseModel):
    """Input schema for appending to a file."""
    path: str = Field(..., description="Absolute path of the file to append to")
    content: str = Field(..., description="Content to append to the file")


class AppendFileTool(BaseTool):
    name = "append_file"
    description = "Append content to an existing file."
    input_schema = AppendFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Append content to a file."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        content = input["content"]
        
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(content)
            
            # Get file size after appending
            stat = os.stat(path)
            
            return {
                "success": True,
                "path": path,
                "size_bytes": stat.st_size,
                "bytes_appended": len(content)
            }
        except PermissionError:
            return {
                "success": False,
                "error": f"Permission denied to append to: {path}",
                "path": path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


# ============================================================================
# File Manipulation Operations
# ============================================================================

class CopyFileInput(BaseModel):
    """Input schema for copying a file."""
    source_path: str = Field(..., description="Absolute path of the source file")
    destination_path: str = Field(..., description="Absolute path where to copy the file")


class CopyFileTool(BaseTool):
    name = "copy_file"
    description = "Copy a file from one location to another."
    input_schema = CopyFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Copy a file."""
        source = input["source_path"]
        destination = input["destination_path"]
        blocked = _blocked(source, destination)
        if blocked:
            return blocked
        
        try:
            # Ensure destination directory exists
            dest_dir = Path(destination).parent
            if not dest_dir.exists():
                dest_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy the file
            Path(destination).write_text(
                Path(source).read_text(encoding="utf-8"),
                encoding="utf-8"
            )
            
            stat = os.stat(destination)
            
            return {
                "success": True,
                "source": source,
                "destination": destination,
                "size_bytes": stat.st_size
            }
        except PermissionError:
            return {
                "success": False,
                "error": "Permission denied",
                "source": source,
                "destination": destination
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "source": source,
                "destination": destination
            }


class DeleteFileInput(BaseModel):
    """Input schema for deleting a file."""
    path: str = Field(..., description="Absolute path of the file to delete")


class DeleteFileTool(BaseTool):
    name = "delete_file"
    description = "Delete (remove) a file."
    input_schema = DeleteFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Delete a file."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        
        try:
            if os.path.exists(path):
                os.remove(path)
                
                return {
                    "success": True,
                    "path": path
                }
            else:
                return {
                    "success": False,
                    "error": f"File does not exist: {path}",
                    "path": path
                }
        except PermissionError:
            return {
                "success": False,
                "error": "Permission denied to delete file",
                "path": path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


class CreateDirectoryInput(BaseModel):
    """Input schema for creating a directory."""
    path: str = Field(..., description="Absolute path of the directory to create")


class CreateDirectoryTool(BaseTool):
    name = "create_directory"
    description = "Create a new directory (creates parent directories if they don't exist)."
    input_schema = CreateDirectoryInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Create a directory."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        
        try:
            existed_before = Path(path).exists()
            Path(path).mkdir(parents=True, exist_ok=True)

            return {
                "success": True,
                "path": path,
                "created": not existed_before,
                "exists": Path(path).exists()
            }
        except PermissionError:
            return {
                "success": False,
                "error": f"Permission denied to create directory at: {path}",
                "path": path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


class MoveFileInput(BaseModel):
    """Input schema for moving (renaming) a file."""
    source_path: str = Field(..., description="Absolute path of the source file")
    destination_path: str = Field(..., description="Absolute path of the destination")


class MoveFileTool(BaseTool):
    name = "move_file"
    description = "Move (rename) a file from one location to another."
    input_schema = MoveFileInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Move a file."""
        source = input["source_path"]
        destination = input["destination_path"]
        blocked = _blocked(source, destination)
        if blocked:
            return blocked
        
        try:
            os.rename(source, destination)
            
            return {
                "success": True,
                "source": source,
                "destination": destination
            }
        except PermissionError:
            return {
                "success": False,
                "error": "Permission denied",
                "source": source,
                "destination": destination
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "source": source,
                "destination": destination
            }


# ============================================================================
# File Info Operations
# ============================================================================

class FileInfoInput(BaseModel):
    """Input schema for getting file information."""
    path: str = Field(..., description="Absolute path of the file or directory")


class GetFileInfoTool(BaseTool):
    name = "get_file_info"
    description = "Get detailed information about a file or directory."
    input_schema = FileInfoInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        """Get file/directory information."""
        path = input["path"]
        blocked = _blocked(path)
        if blocked:
            return blocked
        
        try:
            if not os.path.exists(path):
                return {
                    "success": False,
                    "error": f"Path does not exist: {path}",
                    "path": path
                }
            
            stat = os.stat(path)
            is_dir = Path(path).is_dir()
            
            result = {
                "success": True,
                "exists": True,
                "is_directory": is_dir,
                "type": "directory" if is_dir else "file",
                "path": path
            }
            
            # File-specific info
            if not is_dir:
                result.update({
                    "size_bytes": stat.st_size,
                    "last_modified": str(stat.st_mtime),
                    "last_accessed": str(stat.st_atime),
                    "created": str(stat.st_ctime)
                })
            
            # Directory-specific info
            else:
                try:
                    dir_entries = list(Path(path).iterdir())
                    result.update({
                        "entry_count": len(dir_entries),
                        "last_modified": str(stat.st_mtime)
                    })
                except Exception as e:
                    result["error"] = f"Could not list directory contents: {str(e)}"
            
            return result
        except PermissionError:
            return {
                "success": False,
                "error": f"Permission denied to access: {path}",
                "path": path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "path": path
            }


# ============================================================================
# Main Registry (optional)
# ============================================================================

def register_file_tools() -> list[BaseTool]:
    """Register all file system tools."""
    return [
        ReadFileTool(),
        ReadMultipleFilesTool(),
        ListDirectoryTool(),
        WriteFileTool(),
        AppendFileTool(),
        CopyFileTool(),
        DeleteFileTool(),
        CreateDirectoryTool(),
        MoveFileTool(),
        GetFileInfoTool()
    ]
