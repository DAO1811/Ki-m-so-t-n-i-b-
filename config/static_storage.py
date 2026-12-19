"""Static files whose names carry a hash of their content (v132).

collectstatic writes app.css as app.1a2b3c4d5e6f.css, and {% static %} links
the hashed name. After a release every browser loads the new scripts and
styles: a changed file gets a new name, so no cached old copy is used, while
unchanged files stay cached. The plain names are still collected, so links
written into scripts (/static/face/vendor/..., /static/chat-assets/...) work
as before.
"""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class HashedStaticStorage(CompressedManifestStaticFilesStorage):
    # Module scripts load each other by name (assistant.js imports
    # assistant-cloud.js; face/login-page.js imports scan.js, which imports
    # engine.js): those imports point at the hashed names too, so a page never
    # mixes a new script with an old cached one.
    support_js_module_import_aggregation = True
