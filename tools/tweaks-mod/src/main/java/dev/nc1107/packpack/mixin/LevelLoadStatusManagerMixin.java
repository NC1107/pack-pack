package dev.nc1107.packpack.mixin;

import com.llamalad7.mixinextras.injector.ModifyReturnValue;
import dev.nc1107.packpack.JoinHold;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.multiplayer.LevelLoadStatusManager;
import net.minecraft.client.player.LocalPlayer;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;

/** The loading screen after a login stays until the sea round the player is drawn (JoinHold). */
@Mixin(LevelLoadStatusManager.class)
public abstract class LevelLoadStatusManagerMixin {

    @Shadow
    @Final
    private LocalPlayer player;

    @Shadow
    @Final
    private ClientLevel level;

    @ModifyReturnValue(method = "levelReady", at = @At("RETURN"))
    private boolean packpack$drawnToo(boolean ready) {
        return ready && !JoinHold.keepsScreen(player, level);
    }
}
