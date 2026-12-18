package dev.nc1107.packpack;

import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;

@Mod(PackPackTweaks.MOD_ID)
public class PackPackTweaks {
    public static final String MOD_ID = "packpack_tweaks";

    public PackPackTweaks(IEventBus modBus) {
        JitGuard.register(modBus);
        PackPackTab.register(modBus);
        RelicBlocks.register(modBus);
        SeaSediment.register(modBus);
        SedimentPatches.register(modBus);
        VentFields.register(modBus);
        FishTrap.register(modBus);
        Toxicity.register(modBus);
        RelicSystems.register(modBus);
        Harpoon.register(modBus);
        RelicShaftSeal.register(modBus);
        DomeAirlock.register(modBus);
        DomeCityFeature.register(modBus);
        CouncilTerminal.register(modBus);
        CouncilGoods.init();
        RelicThruster.register(modBus);
        RelicHelm.register(modBus);
        ShipWheel.register(modBus);
        HullSearchlight.register(modBus);
        CargoWinch.register(modBus);
        HullAlarm.register(modBus);
        UnplacedWaterLife.register(modBus);
        NeoForge.EVENT_BUS.register(SeaLife.class);
        NeoForge.EVENT_BUS.register(StuckSwimmer.class);
        NeoForge.EVENT_BUS.register(StartSanctuary.class);
        NeoForge.EVENT_BUS.register(DomeWaterLife.class);
        NeoForge.EVENT_BUS.register(SharkFight.class);
        NeoForge.EVENT_BUS.register(LostSub.class);
        NeoForge.EVENT_BUS.register(ToxicAir.class);
        NeoForge.EVENT_BUS.register(PressurePockets.class);
        NeoForge.EVENT_BUS.register(DomeClearance.class);
        modBus.addListener(LostSub::requestLostCities);
        modBus.addListener(DomeClearance::requestLostCities);
        modBus.addListener(FirstAirlock::requestLostCities);
    }
}
