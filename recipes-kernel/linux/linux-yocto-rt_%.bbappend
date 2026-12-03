# linux-yocto-rt for STM32MP1 machines, on top of linux-yocto%.bbappend, which applies to it as well. The
# kernel-cache turns on PREEMPT_RT only in its preempt-rt kernel type, which a machine built from a defconfig never
# includes, so this fragment turns it on. Select it with PREFERRED_PROVIDER_virtual/kernel = "linux-yocto-rt".
SRC_URI:append:stm32mp1 = " file://preempt-rt.cfg"
