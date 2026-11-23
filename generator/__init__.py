"""Random generator of selected variables for automated problem generation."""

__version__ = 'v1.0.0'

from .extra_types import VariableError
from .var_generator import generate

__all__ = ['VariableError', 'generate']
