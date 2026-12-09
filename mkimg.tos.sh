# Профиль Alpine для TOS. Подключается mkimage.sh из aports/scripts.
profile_tos() {
	profile_standard
	profile_abbrev="tos"
	title="TOS"
	desc="TOS terminal OS (лёгкая сборка)"
	apkovl="aports/scripts/genapkovl-tos.sh"
	apks="$apks python3 ncurses-terminfo-base"
}
