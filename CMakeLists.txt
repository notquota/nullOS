cmake_minimum_required(VERSION 3.20)

project(NullOS LANGUAGES NONE)


set(
    DISK_MIB
    1024
    CACHE STRING
    "New disk size in MiB"
)


file(
    GLOB_RECURSE SOURCES
    CONFIGURE_DEPENDS

    "${CMAKE_CURRENT_SOURCE_DIR}/kernel/*.c"
    "${CMAKE_CURRENT_SOURCE_DIR}/kernel/*.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/kernel/*.S"
    "${CMAKE_CURRENT_SOURCE_DIR}/kernel/*.ld"

    "${CMAKE_CURRENT_SOURCE_DIR}/boot/*"
    "${CMAKE_CURRENT_SOURCE_DIR}/userspace/*"
)


set(
    IMAGE
    "${CMAKE_CURRENT_BINARY_DIR}/boot/nullos.img"
)


add_custom_command(

    OUTPUT "${IMAGE}"

    COMMAND bash
        "${CMAKE_CURRENT_SOURCE_DIR}/tools/build.sh"
        "${CMAKE_CURRENT_BINARY_DIR}"
        "${DISK_MIB}"

    DEPENDS
        ${SOURCES}
        tools/build.sh
        tools/format-nullfs.py

    VERBATIM
)


add_custom_target(

    nullos_boot ALL

    DEPENDS "${IMAGE}"
)