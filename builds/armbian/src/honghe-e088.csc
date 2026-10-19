# Local, experimental board definition. Not official Armbian board support.
source "${SRC}/config/boards/orangepi5-plus.conf"
enable_extension "honghe-kernel-pin"
BOARD_NAME="HiteVision HongHe E088"
BOARD_VENDOR="hitevision"
BOARD_MAINTAINER=""
KERNEL_TARGET="vendor"
KERNEL_TEST_TARGET="vendor"
BOOT_SUPPORT_SPI="no"
# The matching native DTB is adapted offline after the upstream image build.
BOOT_FDT_FILE="rockchip/rk3588-orangepi-5-plus.dtb"
