"""Sphinx configuration for the repoplone documentation."""

from datetime import datetime
from packaging.version import Version
from pathlib import Path

import sys


sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from repoplone import __version__


project = "repoplone"
author = "Plone Community"
trademark_name = "Plone"
copyright = str(datetime.now().year)  # noqa: A001
# The full version, including alpha/beta/rc tags.
release = __version__
# The short X.Y version.
version = "v" + Version(release).base_version

templates_path = ["_templates"]

extensions = [
    "myst_parser",
    "notfound.extension",
    "sphinx.ext.intersphinx",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinx_sitemap",
    "sphinxext.opengraph",
]

exclude_patterns = [
    "_build",
    "_generate",
    "_generated",
    "_styles",
]

# -- MyST -------------------------------------------------------------------

myst_enable_extensions = [
    "attrs_inline",
    "colon_fence",
    "deflist",
    "linkify",
    "substitution",
]
myst_heading_anchors = 3

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "plone": ("https://6.docs.plone.org/", None),
}

# -- Link checking ----------------------------------------------------------

linkcheck_ignore = [
    r"http://localhost.*",
    r"http://127\.0\.0\.1.*",
    # Anchors on GitHub are generated client-side.
    r"https://github\.com/.*#.*",
    # npm answers automated clients with 403.
    r"https://www\.npmjs\.com/.*",
    # A released changelog entry links to a URL that never existed.
    r"https://github\.com/kitconcept-website$",
]

# -- HTML output ------------------------------------------------------------

html_theme = "plone_sphinx_theme"
html_logo = "_static/logo.svg"
html_favicon = "_static/favicon.ico"

html_theme_options = {
    "icon_links": [
        {
            "name": "GitHub",
            "url": "https://github.com/plone/repoplone",
            "icon": "fa-brands fa-square-github",
            "type": "fontawesome",
        },
        {
            "name": "PyPI",
            "url": "https://pypi.org/project/repoplone/",
            "icon": "fa-brands fa-python",
            "type": "fontawesome",
        },
    ],
    "logo": {"text": "repoplone"},
    "navigation_with_keys": True,
    "path_to_docs": "docs",
    "repository_branch": "main",
    "repository_url": "https://github.com/plone/repoplone",
    "search_bar_text": "Search",
    "show_toc_level": 2,
    "use_edit_page_button": True,
    "use_issues_button": True,
    "use_repository_button": True,
}

html_sidebars = {
    "**": [
        "navbar-logo",
        "search-button-field",
        "sbt-sidebar-nav",
    ]
}

html_title = f"{project} {release}"
html_extra_path = ["robots.txt"]
html_static_path = ["_static"]

# The trailing slash matters: sphinxext.opengraph joins page URLs to it with
# urljoin, which drops the last path segment of a base without one.
html_baseurl = "https://plone.github.io/repoplone/"
sitemap_url_scheme = "{link}"
sitemap_filename = "sitemap-custom.xml"

ogp_site_url = html_baseurl
ogp_site_name = project
