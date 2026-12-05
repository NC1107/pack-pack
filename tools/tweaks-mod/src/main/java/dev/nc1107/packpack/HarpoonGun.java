package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResultHolder;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.level.Level;

/** Use fires the bolt; use again reels in what it hooked, or winds in a bolt that found nothing. */
public final class HarpoonGun extends Item {
    public HarpoonGun(Properties properties) {
        super(properties);
    }

    @Override
    public InteractionResultHolder<ItemStack> use(Level level, Player player, InteractionHand hand) {
        ItemStack gun = player.getItemInHand(hand);
        if (!level.isClientSide) {
            HarpoonBolt out = HarpoonBolt.outstanding(player);
            if (out != null) {
                out.useGun();
            } else {
                gun.hurtAndBreak(1, player, LivingEntity.getSlotForHand(hand));
                level.addFreshEntity(HarpoonBolt.fire(player));
                level.playSound(null, player.getX(), player.getY(), player.getZ(), SoundEvents.CROSSBOW_SHOOT,
                        SoundSource.PLAYERS, 0.8f, 1.4f);
            }
            player.getCooldowns().addCooldown(this, HarpoonLine.RECOIL_TICKS);
        }
        return InteractionResultHolder.sidedSuccess(gun, level.isClientSide);
    }

    @Override
    public boolean isValidRepairItem(ItemStack gun, ItemStack material) {
        return material.is(Items.COPPER_INGOT);
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltip, TooltipFlag flag) {
        tooltip.add(Component.translatable("item.packpack_tweaks.harpoon_gun.tooltip.use").withStyle(ChatFormatting.GRAY));
        tooltip.add(Component.translatable("item.packpack_tweaks.harpoon_gun.tooltip.repair").withStyle(ChatFormatting.DARK_GRAY));
    }
}
