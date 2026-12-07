"""

 Copyright (c) 2025 Jean-Marie Jacquet and Manel Barkallah
 
 Permission is hereby granted, free of charge, to any person obtaining
 a  copy of  this  software and  associated  documentation files  (the
 "Software"), to  deal in the Software  without restriction, including
 without limitation the  rights to use, copy,  modify, merge, publish,
 distribute, sublicense,  and/or sell copies  of the Software,  and to
 permit persons to whom the Software is furnished to do so, subject to
 the following conditions:
 
 The  above  copyright notice  and  this  permission notice  shall  be
 included in all copies or substantial portions of the Software.
 
 THE  SOFTWARE IS  PROVIDED "AS  IS",  WITHOUT WARRANTY  OF ANY  KIND,
 EXPRESS OR  IMPLIED, INCLUDING BUT  NOT LIMITED TO THE  WARRANTIES OF
 MERCHANTABILITY,    FITNESS   FOR    A    PARTICULAR   PURPOSE    AND
 NONINFRINGEMENT. IN NO  EVENT SHALL THE AUTHORS  OR COPYRIGHT HOLDERS
 BE LIABLE  FOR ANY CLAIM, DAMAGES  OR OTHER LIABILITY, WHETHER  IN AN
 ACTION OF  CONTRACT, TORT OR  OTHERWISE, ARISING  FROM, OUT OF  OR IN
 CONNECTION WITH  THE SOFTWARE  OR THE  USE OR  OTHER DEALINGS  IN THE
 SOFTWARE.

"""


from data_structures import (
    Abs_SITerm,
    SI_ATOMIC,
    SI_COMPOSED,
    SI_HORN_CLAUSE,
    SI_PRGM,
    SI_THEORIES, 
    Abs_AG,
    AST_PRIMITIVE,
    Abs_Aux_Fct,
    AST_CLOSE_FUNCTION,
)

from store import STORE

import os as _os

def _debug(*args, **kwargs):
    if _os.environ.get('B4P_DEBUG'):
        print(*args, **kwargs)


class Interpreter:
    def __init__(self, store):
        self.theStore = store

    def eval(self,ast,pid):
        if isinstance(ast, Abs_AG):
            return self.eval_primitive(ast,pid)
        elif isinstance(ast, Abs_Aux_Fct):
            return self.eval_aux_fct(ast,pid)
        else:
            _debug("Not yet treated")
            return (False,"Statement not yet treated")

        
    def eval_primitive(self,ast,pid):
        prim = ast.primitive
        functor = ast.argument.functor
        sarg = str(ast.argument)
        if prim == "tell":
            _debug(f"functor = {functor}")
            rsarg = sarg
            _debug(f"rsarg = {rsarg}")
            return self.theStore.tell(functor,rsarg,pid)
        elif prim == "ask":
            _debug(f"functor = {functor}")
            rsarg = sarg
            _debug(f"rsarg = {rsarg}")
            return self.theStore.ask(functor,rsarg,pid)
        elif prim == "reset":
            return self.theStore.reset_store(pid)
        elif prim == "get":
            _debug(f"functor = {functor}")
            rsarg = sarg
            _debug(f"rsarg = {rsarg}")
            return self.theStore.get(functor,rsarg,pid)
        elif prim == "nask":
            _debug(f"functor = {functor}")
            rsarg = sarg
            _debug(f"rsarg = {rsarg}")
            return self.theStore.nask(functor,rsarg,pid)
        elif prim == "inbb":
            _debug(f"functor = {functor}")
            rsarg = sarg
            _debug(f"rsarg = {rsarg}")
            return self.theStore.inbb(functor,rsarg,pid)
        elif prim == "tellprgm":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "prgm(" + sarg + ")"
            return self.theStore.tell(functor,rsarg,pid)
        elif prim == "askprgm":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "prgm"
            return self.theStore.ask(functor,rsarg,pid)
        elif prim == "getprgm":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "prgm(" + sarg + ")"
            return self.theStore.get(functor,rsarg,pid)
        elif prim == "naskprgm":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "prgm"
            return self.theStore.nask(functor,rsarg,pid)
        elif prim == "inprgm":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "prgm"
            return self.theStore.inbb(functor,rsarg,pid)
        elif prim == "tellth":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "th(" + sarg + ")"
            return self.theStore.tell(functor,rsarg,pid)
        elif prim == "askth":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "th"
            return self.theStore.ask(functor,rsarg,pid)
        elif prim == "getth":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "th(" + sarg + ")"
            return self.theStore.get(functor,rsarg,pid)
        elif prim == "naskth":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "th"
            return self.theStore.nask(functor,rsarg,pid)
        elif prim == "inth":
            _debug(f"functor = {functor}")
            _debug(f"sarg = {sarg}")
            rsarg = "th"
            return self.theStore.inbb(functor,rsarg,pid)
        else:
            _debug("error in evaluating primitive")
            return (False, "Error in evaluating a primitive") 

    def eval_aux_fct(self,ast,pid):
        pid.send("closed".encode("utf-8"))
        return (True,"close")
        
