#include <efi.h>
#include <efilib.h>
EFI_STATUS efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *system) {
    InitializeLib(image,system);
    uefi_call_wrapper(BS->SetWatchdogTimer,4,0,0,0,0);
#ifdef BM_DEBUG
    const char *s="DIAGNOSTICS started\n";
    while(*s) __asm__ volatile("outb %0, %1" :: "a"((unsigned char)*s++), "Nd"((unsigned short)0xe9));
#endif
    uefi_call_wrapper(ST->ConOut->ClearScreen,1,ST->ConOut);
    Print(L"\r\n  PRISM BOOT MANAGER / SYSTEM CHECK\r\n\r\n");
    Print(L"  A separate EFI program is now running.\r\n");
    Print(L"  The boot manager successfully loaded and started this image.\r\n\r\n");
    Print(L"  Firmware: %s\r\n",ST->FirmwareVendor);
    Print(L"  UEFI revision: %d.%02d\r\n",ST->Hdr.Revision>>16,ST->Hdr.Revision&0xffff);
    EFI_LOADED_IMAGE *loaded=0;
    if(!EFI_ERROR(uefi_call_wrapper(BS->HandleProtocol,3,image,&LoadedImageProtocol,(void**)&loaded)) && loaded->LoadOptionsSize)
        Print(L"  Load options: %s\r\n",(CHAR16*)loaded->LoadOptions);
    Print(L"\r\n  Press any key to return to the boot menu.\r\n");
    EFI_INPUT_KEY key; UINTN index;
    do {
        uefi_call_wrapper(BS->WaitForEvent,3,1,&ST->ConIn->WaitForKey,&index);
    } while(EFI_ERROR(uefi_call_wrapper(ST->ConIn->ReadKeyStroke,2,ST->ConIn,&key)));
    return EFI_SUCCESS;
}
