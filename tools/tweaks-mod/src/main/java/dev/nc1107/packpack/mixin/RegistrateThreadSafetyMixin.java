package dev.nc1107.packpack.mixin;

import com.google.common.collect.ListMultimap;
import com.google.common.collect.Multimap;
import com.google.common.collect.Table;
import dev.nc1107.packpack.SharedRegistrateState;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Every collection {@code accept} and the builders write while mods are being constructed; why is in
 * {@link SharedRegistrateState}. The lock is per collection and held for one call only, so no thread waits on it
 * while it runs a class initialiser, which a lock around {@code accept} as a whole could not promise.
 */
@Mixin(targets = "com.tterrag.registrate.AbstractRegistrate", remap = false)
public abstract class RegistrateThreadSafetyMixin {

    @Shadow
    @Final
    @Mutable
    private Table<Object, Object, Object> registrations;

    @Shadow
    @Final
    @Mutable
    private Multimap<Object, Object> registerCallbacks;

    @Shadow
    @Final
    @Mutable
    private Multimap<Object, Object> afterRegisterCallbacks;

    @Shadow
    @Final
    @Mutable
    private Table<Object, Object, Object> datagensByEntry;

    @Shadow
    @Final
    @Mutable
    private ListMultimap<Object, Object> datagens;

    @Shadow
    @Final
    @Mutable
    private Multimap<Object, Object> creativeModeTabModifiers;

    @Inject(method = "<init>", at = @At("RETURN"))
    private void packpack$guardSharedCollections(CallbackInfo ci) {
        registrations = SharedRegistrateState.guard(registrations);
        registerCallbacks = SharedRegistrateState.guard(registerCallbacks);
        afterRegisterCallbacks = SharedRegistrateState.guard(afterRegisterCallbacks);
        datagensByEntry = SharedRegistrateState.guard(datagensByEntry);
        datagens = SharedRegistrateState.guard(datagens);
        creativeModeTabModifiers = SharedRegistrateState.guard(creativeModeTabModifiers);
    }
}
