# Override the family branch after family configuration has been sourced.
function late_family_config__honghe_kernel_pin() {
    KERNELBRANCH="commit:${HONGHE_KERNEL_COMMIT:?Missing pinned kernel commit}"
    OFFSET=32
}
