"""The hub's write interface.

`app/hublib.py` is the published surface and the only thing outside this
package imports. It is a list of re-exports, which is what makes it readable
as a contract. Nothing is re-exported here: two export lists would be one too
many.

`_store.py` holds the root, the lock and the atomic write. The paths come
from `app/paths.py`.
"""
