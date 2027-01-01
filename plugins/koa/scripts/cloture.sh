#!/bin/sh
# Les temps d'une clôture (/koa:clore, /cloture) qui ne demandent aucun jugement : recenser le périmètre, puis vérifier qu'il est clos.
# Écrits ici plutôt que dans la skill : chaque commande que l'agent recopie et enchaîne est un tour de plus, relu sur tout son
# contexte, au moment où il est le plus gros (épic 200 de KoA : les clôtures pesaient 10 % du cache lu d'un chantier).
#
#   cloture.sh recenser [dossier…]   ce qui reste à faire ; « Périmètre : vide » dispense des étapes 3 à 7
#   cloture.sh verifier [dossier…]   l'état final de chaque dépôt ; sort en 1 si l'un n'est pas propre et à jour
#
# Sans dossier : tout le foyer, celui de la distro d'un agent. Avec : ces dossiers-là et les dépôts qu'ils contiennent — le
# foyer d'un poste porte d'autres projets que celui qu'on clôt.
#
# Ne lit que l'état des dépôts et des conteneurs, et n'écrit rien. POSIX : la distro n'a pas forcément bash.
set -u
# Un chemin par ligne, et rien d'autre ne coupe : le foyer d'un poste peut porter un espace.
IFS='
'

depots() {
    find "$@" -maxdepth 3 -name .git -prune 2>/dev/null | sed 's|/\.git$||' | sort -u
}

# Un démon Docker absent ou figé ne doit pas tenir la clôture : borné quand la distro sait le faire.
borne() {
    if command -v timeout >/dev/null 2>&1; then timeout 10 "$@"; else "$@"; fi
}

docker_lit() {
    command -v docker >/dev/null 2>&1 || return 0
    borne docker "$@" 2>/dev/null
}

# L'écart à l'amont, ou rien si le dépôt n'en a pas.
ecart() {
    git -C "$1" rev-list --left-right --count '@{upstream}...HEAD' 2>/dev/null
}

# Les commits de $2 qu'aucune branche distante ne porte ; rien si le dépôt n'a pas de distant. Une branche neuve n'a pas
# d'amont : son écart est vide, et elle passait pour poussée (01/01/2027) — du travail perdu avec la distro.
inedits() {
    [ -n "$(git -C "$1" remote 2>/dev/null)" ] || return 0
    n=$(git -C "$1" rev-list --count "$2" --not --remotes -- 2>/dev/null)
    if [ "${n:-0}" != "0" ]; then echo "$n"; fi
}

# Les autres branches locales qui portent des commits jamais poussés : « branche<tab>commits ».
branches_inedites() {
    courante=$(git -C "$1" symbolic-ref -q --short HEAD 2>/dev/null)
    for b in $(git -C "$1" for-each-ref --format='%(refname:short)' refs/heads 2>/dev/null); do
        [ "$b" = "$courante" ] && continue
        k=$(inedits "$1" "refs/heads/$b")
        if [ -n "$k" ]; then printf '%s\t%s\n' "$b" "$k"; fi
    done
}

# Ce qui empêche de croire un dépôt : git ne le lit pas, ou une opération y est restée en plan. Rien s'il va bien.
empechement() {
    if ! git -C "$1" rev-parse --git-dir >/dev/null 2>&1; then echo "illisible par git"; return; fi
    for m in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD; do
        if (cd "$1" && [ -e "$(git rev-parse --git-path "$m")" ]); then echo "opération en cours ($m)"; return; fi
    done
}

recenser() {
    echo "cluster=${KOA_CLUSTER:-} qg=${KOA_QG:-}"
    carte=""
    if [ -n "${KOA_QG:-}" ] && [ -f "$KOA_QG/CLAUDE.md" ]; then carte="$KOA_QG/CLAUDE.md"; fi
    perimetre=0
    for r in $(depots "$@"); do
        nom=${r##*/}
        x=$(empechement "$r")
        if [ -n "$x" ]; then
            echo "à regarder : $r, $x"
            perimetre=$((perimetre + 1))
        fi
        if [ -n "$(git -C "$r" status --porcelain 2>/dev/null)" ]; then
            echo "modifié : $r"
            perimetre=$((perimetre + 1))
        fi
        avance=$(ecart "$r" | awk '{print $2}')
        if [ -z "$avance" ]; then avance=$(inedits "$r" HEAD); fi
        if [ -n "$avance" ] && [ "$avance" != "0" ]; then
            echo "non poussé : $r ($avance commit(s))"
            perimetre=$((perimetre + 1))
        fi
        for l in $(branches_inedites "$r"); do
            echo "branche absente du distant : $r ${l%%	*} (${l##*	} commit(s))"
            perimetre=$((perimetre + 1))
        done
        if [ -z "$(git -C "$r" remote 2>/dev/null)" ]; then echo "sans dépôt distant : $r"; fi
        if [ -n "$carte" ] && [ "$r" != "${KOA_QG:-}" ] && ! grep -qF "$nom" "$carte"; then
            echo "hors de la carte du QG : $r"
        fi
    done

    # Avec leur fichier : c'est lui qu'on passe à `down`. La première ligne est l'en-tête.
    composes=$(docker_lit compose ls | sed 1d)
    if [ -n "$composes" ]; then
        echo "composes :"
        echo "$composes" | sed 's/^/  /'
        perimetre=$((perimetre + 1))
    fi
    docker_lit ps --format '{{.Names}}	{{.Label "com.docker.compose.project"}}' | sed 's/^/conteneur : /'

    # Les skills de synchro de données du projet, à lancer avant l'arrêt des conteneurs.
    # Les rituels parlent de synchro sans en être une : sans les écarter, une clôture se lancerait elle-même.
    for d in "$@"; do
        for f in "$d"/.claude/skills/*/SKILL.md "$d"/*/.claude/skills/*/SKILL.md; do
            # Au foyer, ~/.claude est à l'utilisateur, pas à un projet.
            case "$f" in "$HOME"/.claude/*|*/cloture/SKILL.md|*/capitalize/SKILL.md) continue ;; esac
            if [ -f "$f" ] && grep -qiE 'name: .*sync|description: .*(sync|synchro)' "$f"; then
                echo "synchro : $f"
                perimetre=$((perimetre + 1))
            fi
        done
    done

    if [ "$perimetre" -eq 0 ]; then
        echo "Périmètre : vide. Rien à committer ni à pousser, aucune synchro, aucun compose."
    else
        echo "Périmètre : $perimetre point(s) à traiter."
    fi
}

verifier() {
    echec=0
    for r in $(depots "$@"); do
        printf '%-28s ' "${r#"$HOME"/}"
        x=$(empechement "$r")
        if [ -n "$x" ]; then
            echo "À REGARDER : $x"
            echec=1
            continue
        fi
        if [ -z "$(git -C "$r" status --porcelain 2>/dev/null)" ]; then
            printf 'propre  '
        else
            printf 'SALE    '
            echec=1
        fi
        e=$(ecart "$r" | awk '{print $1 "/" $2}')
        n=$(inedits "$r" HEAD)
        if [ -z "$e" ] && [ -n "$n" ]; then
            echo "sans amont, $n commit(s) jamais poussé(s)"
            echec=1
        elif [ -z "$e" ]; then
            echo "sans amont"
        elif [ "$e" = "0/0" ]; then
            echo "à jour"
        else
            echo "retard/avance : $e"
            echec=1
        fi
        # Dite sans faire échouer : une vieille branche peut être laissée exprès, mais pas en silence.
        for l in $(branches_inedites "$r"); do
            echo "  branche absente du distant : ${l%%	*} (${l##*	} commit(s))"
        done
    done
    docker_lit ps --format '{{.Names}}	{{.Label "com.docker.compose.project"}}' | sed 's/^/conteneur : /'
    return "$echec"
}

action=${1:-}
if [ $# -gt 0 ]; then shift; fi
if [ $# -eq 0 ]; then set -- "$HOME"; fi
for d in "$@"; do
    # Un dossier mal écrit donnerait un périmètre vide, donc une clôture qui n'a rien regardé.
    if [ ! -d "$d" ]; then echo "dossier introuvable : $d" >&2; exit 2; fi
done
case "$action" in
    recenser) recenser "$@" ;;
    verifier) verifier "$@" ;;
    *) echo "usage : cloture.sh recenser|verifier [dossier…]" >&2; exit 2 ;;
esac
