# agentic-jobseek toolkit, on the fleet's shared repo shape (github:ismailkattakath/repo-kit).
#
#   nix develop           → the toolchain in perSystem.repoKit.devPackages (the ONE list;
#                           requiredBins guards the binary names)
#   nix fmt               → treefmt (nixfmt + ruff-format + shfmt)
#   nix flake check       → treefmt + toolchain-complete + the generated-file drift checks
#                           + the offline project gate (see checks.project-gate)
#   nix run .#write-files → regenerate LICENSE, .envrc, .editorconfig, devcontainer.json
#
# NOT in the shell on purpose: `jsonresume`. It is the fleet's wrapper (kattakath/nix-config
# packages/jsonresume.nix); vendoring it here would be a second copy to drift. It stays an
# operator-PATH tool, now used only for `validate` — PDFs render with the repo's own Typst theme
# (theme/, docs/adr/0005-own-theme.md), which is why typst IS in the shell.
{
  description = "agentic-jobseek — an evidence-gated job search run from Claude Code; data lives in Drive";

  inputs = {
    repo-kit.url = "github:ismailkattakath/repo-kit";
    nixpkgs.follows = "repo-kit/nixpkgs";
    flake-parts.follows = "repo-kit/flake-parts";
    # The house style: fonts, colours and the Typst token package the résumé theme imports
    # (theme/lib.typ). Source only — no flake outputs are used.
    kattakath-skills = {
      url = "github:kattakath/skills";
      flake = false;
    };
    # Every Apify call, cap and ledger line (docs/adr/0013): the jobseek-apify CLI and the
    # profiles-valid check, from harness.toml + actors/ + records/. Tracks main: flake.lock pins
    # it and update-flake-lock moves it under the shared checks.
    nix-apify = {
      url = "github:kattakath/nix-apify";
      inputs.repo-kit.follows = "repo-kit";
    };
  };

  outputs =
    inputs@{
      flake-parts,
      repo-kit,
      kattakath-skills,
      nix-apify,
      ...
    }:
    flake-parts.lib.mkFlake { inherit inputs; } {
      imports = [ repo-kit.flakeModules.default ];

      repoKit = {
        name = "agentic-jobseek";
        license = {
          spdx = "MIT";
          year = "2026";
          holder = "Ismail Kattakath";
        };
        # .claude/settings.json is generated: these keys, plus repo-kit's attribution block
        # (no AI trailer, PR footer or session link; fleet audit A1). Edit here, then write-files.
        claude = {
          enable = true;
          settings = {
            # Approves .mcp.json's one server, the headless weekly run's Workspace route (ADR-0009 § 3.5).
            enabledMcpjsonServers = [ "kws-headless" ];
            permissions = {
              allow = [
                "Read(./docs/**)"
                "Read(./.claude/**)"
                "Bash(scripts/evidence.sh *)"
                "Bash(scripts/final-check.py *)"
                "Bash(jsonresume validate *)"
                "Bash(jsonresume text *)"
                "Bash(pdfinfo *)"
                "Bash(pdftotext *)"
                "Bash(shellcheck *)"
              ];
              deny = [
                "Read(./.env)"
                "Read(./.env.*)"
                "Read(./.envrc.local)"
                "Edit(./.envrc.local)"
                "Bash(secret reveal *)"
                "mcp__claude_ai_Google_Drive__*"
              ];
            };
            hooks.SessionStart = [
              {
                matcher = "*";
                hooks = [
                  {
                    type = "command";
                    command = "bash \"\${CLAUDE_PROJECT_DIR:-.}/scripts/evidence-digest.sh\"";
                    timeout = 5;
                  }
                ];
              }
            ];
          };
        };
      };

      perSystem =
        { lib, pkgs, ... }:
        let
          # What scripts/theme-render.sh reads as $HOUSE_STYLE. ONE binding for the devShell AND the gate.
          houseStyle = "${kattakath-skills}/plugins/house-style/skills/house-style";
          # What scripts/pdf-gate.py reads as $ATS_SAFE_PDF: ats-safe-pdf's pdf-check scripts, from
          # the same pin. ONE binding for the devShell AND the gate.
          atsSafePdf = "${kattakath-skills}/plugins/ats-safe-pdf/skills/ats-safe-pdf";
          # The career-site pull's CLI (nix run .#jobseek-apify) and its profiles-valid check.
          # cli-spec-drift and agents-md-drift are left out: they would add generated copies here.
          apify = nix-apify.lib.mkConsumer {
            inherit pkgs;
            harness = ./harness.toml;
            secretItems.APIFY_TOKEN = "apify:api.apify.com:token"; # a Keychain item NAME, never a value
          };

          # The scripts' python, plus pyftsubset with woff2 output for theme/web/build.mjs.
          gatePython = pkgs.python3.withPackages (ps: [
            ps.jsonschema
            ps.fonttools
            ps.brotli
          ]);

          gateSrc = lib.fileset.toSource {
            root = ./.;
            fileset = lib.fileset.unions [
              ./scripts
              ./routines # env-drift-test reads the routine's Inputs table and setup.sh's pin
              ./apps-script
              ./templates
              ./schemas
              ./theme
            ];
          };
        in
        {
          repoKit = {
            devPackages = with pkgs; [
              jq
              postgresql
              poppler-utils
              gatePython
              nodejs
              typst
              verapdf
              shellcheck
              gh
              git
            ];
            # Binaries the scripts and skills shell out to. A package name is not a binary name
            # (postgresql ships psql; poppler-utils ships pdfinfo) — that map is what this guards.
            requiredBins = [
              "jq"
              "psql"
              "pdfinfo"
              "pdftotext"
              "python3"
              "node"
              "pyftsubset"
              "typst"
              "verapdf"
              "pdffonts"
              "shellcheck"
              "gh"
              "git"
            ];
            # The operator sets JOBSEEK_DRIVE_DIR (and JOBSEEK_MASTER_URL) in a gitignored
            # .envrc.local, which the generated .envrc sources before `use flake`.
            shellHook = ''
              export HOUSE_STYLE=${houseStyle}
              export ATS_SAFE_PDF=${atsSafePdf}
              [ -n "''${JOBSEEK_DRIVE_DIR:-}" ] || echo "agentic-jobseek: JOBSEEK_DRIVE_DIR is unset (set it in .envrc.local; README § Install)"
            '';
          };

          treefmt = {
            programs.ruff-format.enable = true;
            programs.shfmt.enable = true;
            settings.global.excludes = [
              "*.lock"
              "flake.lock"
              "result"
              "result-*"
            ];
          };

          # Offline: no Drive, no database. Each command on its own line — under the builder's
          # `set -e` a failing `a` in an `a && b` list does not stop the script.
          apps.jobseek-apify = apify.apps.jobseek-apify;
          checks.profiles-valid = apify.checks.profiles-valid;

          checks.project-gate =
            pkgs.runCommandLocal "project-gate"
              {
                nativeBuildInputs = with pkgs; [
                  shellcheck
                  gatePython
                  curl
                  typst
                  poppler-utils
                  verapdf
                  nodejs
                  runitor
                  markdownlint-cli2 # house-style's doc_md.py --check fails closed without it
                ];
              }
              ''
                cp -R ${gateSrc}/. gate
                chmod -R u+w gate
                cd gate
                shellcheck scripts/*.sh
                # the Apps Script drop (V8): a syntax error would only surface after a deploy
                cp apps-script/inbox-drop/Code.gs drop-code.js
                node --check drop-code.js
                python3 -m json.tool apps-script/inbox-drop/appsscript.json > /dev/null
                python3 -m py_compile scripts/*.py

                mkdir -p fake
                echo '{"basics":{"name":"Jane Doe"}}' > fake/master.json
                export JOBSEEK_MASTER_URL="file://$PWD/fake/master.json"
                JOBSEEK_DRIVE_DIR="$PWD/fake" bash scripts/new-application.sh "Acme Corp" "Staff Engineer"
                app=fake/applications/acme-corp/staff-engineer
                test -f "$app/posting.md"
                test -f "$app/resume.json"
                if grep -rl '{{' "$app"; then echo "placeholders left in the scaffold" >&2; exit 1; fi
                if JOBSEEK_DRIVE_DIR="$PWD/fake" bash scripts/new-application.sh "Acme Corp" "Staff Engineer"; then
                  echo "a duplicate scaffold was not refused" >&2; exit 1
                fi
                # job.json: the scaffolded template must FAIL validation (empty arrays), a filled one must PASS
                if python3 scripts/job-validate.py "$app/job.json"; then
                  echo "an unfilled job.json passed validation" >&2; exit 1
                fi
                python3 - "$app/job.json" <<'PY'
                import json, sys
                p = sys.argv[1]; j = json.load(open(p))
                j.update(responsibilities=["Build APIs"], qualifications=["5+ years"], skills=[{"name": "AWS", "keywords": ["Lambda"]}])
                json.dump(j, open(p, "w"))
                PY
                test "$(python3 scripts/job-validate.py "$app/job.json" --items | wc -l)" -eq 3
                if env -u JOBSEEK_DRIVE_DIR bash scripts/new-application.sh a b; then
                  echo "an unset JOBSEEK_DRIVE_DIR was not refused" >&2; exit 1
                fi
                # Grouping (ADR-0006 § 4i): fabricated items, offline. Same input → same groups;
                # coverage sums; no group over 15; a closing link joins; unscoped issues don't chain.
                python3 scripts/group.py --input scripts/test/group-fixture.json --out g1 --offline
                python3 scripts/group.py --input scripts/test/group-fixture.json --out g2 --offline
                diff -r g1/groups g2/groups
                python3 - <<'PY'
                import json, glob
                cov = json.load(open("g1/coverage.json"))
                groups = {p.split("/")[-1][:-5]: [i["id"] for i in json.load(open(p))["items"]] for p in glob.glob("g1/groups/*.json")}
                assert cov["largest_group"] <= 15, cov
                assert cov["chores"] == 2 and cov["filtered"] == {"copies": 1, "duplicate_of_pr": 1, "pr_merge_commits": 2}, cov
                billing = groups["widgets-billing"]
                assert {"acme/widgets#2", "acme/widgets#10"} <= set(billing), billing
                assert "acme/widgets#11" not in billing and "acme/widgets#12" not in billing, billing
                # the same repo name on GitHub and GitLab keeps two groups (an overwrite lost an item, 2026-11-06)
                assert {"tools-misc", "gl-tools-misc"} <= set(groups), sorted(groups)
                PY
                # prepare.py → briefs (deterministic) and assemble.py → validated proposal (§ 4j)
                python3 scripts/test/pipeline-test.py
                # prepare.py's GitLab client: 429/503 waits Retry-After/RateLimit-Reset; a throttled diff is a note.
                python3 scripts/test/prepare-gitlab-test.py
                # Own theme: render JSON Resume's public sample (MIT), then gate it — ATS-style text
                # order + completeness, and PDF/UA-1 conformance. A real résumé never enters the build.
                export HOME="$PWD"   # typst and veraPDF want a writable home in the sandbox
                export HOUSE_STYLE=${houseStyle}
                bash scripts/theme-render.sh theme/test/sample.resume.json sample.pdf
                python3 scripts/theme-check.py theme/test/sample.resume.json sample.pdf
                verapdf --flavour ua1 --format text sample.pdf > vera.txt
                grep -q '^PASS' vera.txt || { cat vera.txt >&2; exit 1; }
                # The web theme (theme/web, docs/adr/0015): built from the same tokens, then its own tests.
                (cd theme/web && node build.mjs && node --test)
                # Locked facts: tailoring may never change a name, title, date, link or degree.
                python3 scripts/test/facts-check-test.py
                # The merge that builds a résumé from the master refuses every locked field.
                python3 scripts/test/tailor-merge-test.py
                # The ats-safe-pdf gate (scripts/pdf-gate.py): pass, mutants fail, fail closed.
                export ATS_SAFE_PDF=${atsSafePdf}
                python3 scripts/test/pdf-gate-test.py
                # The cover-letter route: letter-render.sh + sidecar, gate passes, a swap fails, résumé pick.
                python3 scripts/test/letter-route-test.py
                # The greeting rule: "Dear Hiring Manager," by default, never a team or "To Whom".
                python3 scripts/test/salutation-check-test.py
                # The down-apply-page watcher: every probe state, notify once, retry on failure, expiry.
                python3 scripts/test/posting-watch-test.py
                # The label gate: a headline that would wrap to a second line fails the render.
                python3 scripts/test/label-fit-test.py
                # The headline's wording ("<level> Engineer · <focus>") and visible-only PDF Keywords.
                python3 scripts/test/label-check-test.py
                # The Doc route on house-style's own scripts (scripts/house-style-dir resolves them;
                # the render check and create -> verify -> relink -> retire live and are tested upstream).
                HOUSE_STYLE_DIR=${houseStyle} python3 scripts/test/doc-route-test.py
                # Employer and metric rows are reviewed one at a time (evidence-review.py high_impact).
                python3 scripts/test/evidence-review-impact-test.py
                # "I applied" recording and the Apply List link check: synthetic folders, local HTTP only.
                python3 scripts/test/mark-applied-test.py
                python3 scripts/test/link-check-test.py
                # Company watchlist feeds: mocked Greenhouse/Ashby/Lever responses, no network.
                python3 scripts/test/watchlist-feed-test.py
                # Job Bank sweep: fabricated search pages, no network; verified-flag, location and facet guards.
                python3 scripts/test/jobbank-feed-test.py
                # The weekly Apify pull, both sources (career sites + ATS index) under ONE ledger:
                # stub CLI, start date, recovery, repeats (docs/adr/0013). nix-apify's own checks
                # (profiles-valid) cover the caps and the ledger ceiling.
                python3 scripts/test/career-sites-pull-test.py
                # The routine's read-only environment drift check (synthetic env and venv).
                python3 scripts/test/env-drift-test.py
                # The weekly gate: a UUID inside a posting URL is not a doc_id citation.
                python3 scripts/test/strategy-check-test.py
                # ADR-0009 § 6: the weekly GRANT line settles absolute vs sliding (no Keychain read).
                python3 scripts/test/grant-age-test.py
                # The success ping: notifies with counts, without SUMMARY, never on a dry run, never fails.
                bash scripts/test/weekly-notify-test.sh
                # claude.ai's 403 (subscription access disabled) fails loudly: non-zero, a named
                # cause, and runitor's /fail body carries it (loopback stub, no network).
                HOUSE_STYLE_DIR=${houseStyle} bash scripts/test/claude-refusal-test.sh
                touch "$out"
              '';
        };
    };
}
