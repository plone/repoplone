---
myst:
  html_meta:
    "description": "Release a Plone project with a backend and a frontend: push to a remote, release both packages, read the result, and recover when the push fails."
    "property=og:description": "Release a Plone project with a backend and a frontend: push to a remote, release both packages, read the result, and recover when the push fails."
    "property=og:title": "Release a backend and a frontend"
    "keywords": "Plone, repoplone, tutorial, release, backend, frontend, compose, recover"
---

(tutorial-release-backend-frontend)=

# Release a backend and a frontend

In this tutorial, we will release a Plone project with a backend and a frontend.
We will release it to a remote, read what the release changed, and then recover from a release whose push fails.

We start from the project of {doc}`adopt-in-an-existing-project`.
Follow that tutorial first, and stay in its `my-site` folder.
The remote lives next to the project, on your computer, and nothing leaves your computer.

(tutorial-release-backend-frontend-remote)=

## Add a remote

A real project pushes to GitHub or GitLab.
Ours pushes to a bare repository in the folder next to it.

<!-- check: start -->
<!-- check: after tutorials/adopt-in-an-existing-project.md -->

```shell
git init --bare ../my-site.git
git remote add origin ../my-site.git
git push -u origin main
```

(tutorial-release-backend-frontend-release)=

## Release

Release a minor version, and answer `y` to each question.

<!-- check: stdin y y y y -->
```shell
uvx repoplone@{{ repoplone_version }} release minor
```

```console
Release my-site

Warnings:
- GITHUB_TOKEN is not present or does not have correct permissions. GitHub release will be skipped. Set the environment variable or authenticate with the `gh` CLI.
   Do you want to continue the release? [y/n] (y):
01/07 Display Changelog
   ==================================================
   ## 1.1.0 (2026-12-04)

   ### my.site

   #### Features

   - Add a content type for events. (#1)




   ### volto-my-site

   #### Features

   - Show events on the home page. (#2)




   ==================================================
   Continue? [y/n] (y):
02/07 Next version
   - Bump version from 1.0.0 to 1.1.0
   Continue? [y/n] (y):
03/07 Update repository components
   - Updated ~/my-site/CHANGELOG.md file
   - Updated ~/my-site/version.txt file
   - Updated ~/my-site/docker-compose.yml file

04/07 Release Python packages
Old: 1.0.0
New: 1.1.0
   - Released my.site: 1.1.0

05/07 Release Node packages
   - Released volto-my-site: 1.1.0

06/07 Commit changes, create tag
   - Created tag 1.1.0

07/07 Summary and goodbye
   - Completed the release of version 1.1.0 from version 1.0.0
   Continue? [y/n] (y):
```

Notice the steps.
`03/07` wrote the repository changelog, the version file, and the compose file.
`04/07` and `05/07` versioned each package and built its changelog.
`06/07` committed, tagged, and pushed.

(tutorial-release-backend-frontend-result)=

## Read the result

The compose file now runs the images of the new version.

```shell
grep image docker-compose.yml
```

```console
    image: ghcr.io/my-org/my-site-backend:1.1.0
    image: ghcr.io/my-org/my-site-frontend:1.1.0
```

The frontend package carries the new version.

```shell
grep version frontend/packages/volto-my-site/package.json
```

```console
  "version": "1.1.0",
```

The frontend app got a copy of the package's changelog.

```shell
diff frontend/CHANGELOG.md frontend/packages/volto-my-site/CHANGELOG.md && echo "Same changelog"
```

```console
Same changelog
```

The remote has the release commit and its tag.

```shell
git log --oneline -1 origin/main
git ls-remote --tags origin | cut -f2
```

```console
2758b04 Release 1.1.0
refs/tags/1.1.0
refs/tags/1.1.0^{}
```

The tag shows twice.
repoplone creates annotated tags, and `^{}` names the commit that the tag points to.

(tutorial-release-backend-frontend-fail)=

## Recover from a rejected push

Pushes fail in real life: a protected branch, a missing permission, a lost connection.
We will make the remote refuse the next push, and recover.

Record a fix, and push it.

```shell
echo "Fix the dates of events." > backend/news/3.bugfix
git add .
git commit -m "Fix event dates"
git push
```

Make the remote refuse every push from now on.

```shell
printf '#!/bin/sh\necho "Pushes are closed."\nexit 1\n' > ../my-site.git/hooks/pre-receive
chmod +x ../my-site.git/hooks/pre-receive
```

Release a patch version.

<!-- check: stdin y y y y -->
```shell
uvx repoplone@{{ repoplone_version }} release patch
```

```console
Release my-site

Warnings:
- GITHUB_TOKEN is not present or does not have correct permissions. GitHub release will be skipped. Set the environment variable or authenticate with the `gh` CLI.
   Do you want to continue the release? [y/n] (y):
01/07 Display Changelog
   ==================================================
   ## 1.1.1 (2026-12-04)

   ### my.site

   #### Bugfixes

   - Fix the dates of events. (#3)




   ### volto-my-site

   No significant changes.




   ==================================================
   Continue? [y/n] (y):
02/07 Next version
   - Bump version from 1.1.0 to 1.1.1
   Continue? [y/n] (y):
03/07 Update repository components
   - Updated ~/my-site/CHANGELOG.md file
   - Updated ~/my-site/version.txt file
   - Updated ~/my-site/docker-compose.yml file

04/07 Release Python packages
Old: 1.1.0
New: 1.1.1
   - Released my.site: 1.1.1

05/07 Release Node packages
   - Released volto-my-site: 1.1.1

06/07 Commit changes, create tag
Error lines received while pushing: error: failed to push some refs to '../my-site.git'
Error lines received while pushing: error: failed to push some refs to '../my-site.git'
   - Created tag 1.1.1

07/07 Summary and goodbye
   - Completed the release of version 1.1.1 from version 1.1.0
   Continue? [y/n] (y):
```

Notice the lines that start with `Error lines received while pushing`.
The remote refused the commit and the tag.
The release still completed, and the command exits with code 0.

Look at the tags of the remote.

```shell
git ls-remote --tags origin | cut -f2
```

```console
refs/tags/1.1.0
refs/tags/1.1.0^{}
```

The remote has no `1.1.1`.
The release commit and its tag exist only in your clone.

Open the remote again, then push the branch and the tag yourself.

```shell
rm ../my-site.git/hooks/pre-receive
git push origin main
git push origin 1.1.1
git ls-remote --tags origin | cut -f2
```

```console
To ../my-site.git
   ea4b2cf..04abc9d  main -> main
To ../my-site.git
 * [new tag]         1.1.1 -> 1.1.1
refs/tags/1.1.0
refs/tags/1.1.0^{}
refs/tags/1.1.1
refs/tags/1.1.1^{}
```

The release is complete.

<!-- check: stop -->

```{seealso}
- {doc}`/how-to/release`, to release a real project, and to recover from the other failures.
- {doc}`/explanation/release-pipeline`, for why a release runs as steps.
- {doc}`upgrade-a-project`, to upgrade Plone and Volto in this project.
```
