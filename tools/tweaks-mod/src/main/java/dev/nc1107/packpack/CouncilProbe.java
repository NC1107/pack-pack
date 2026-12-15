package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.TreeMap;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.ResourceLocationArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.npc.Villager;
import net.minecraft.world.entity.npc.VillagerProfession;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.MerchantOffer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.common.util.FakePlayer;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Test only, op level 4, under "/packpack probe council", all about the first dome's terminal (or the one at the
 * position given by the command's origin when there is no dome): "status" is the board as the screen would list it,
 * "trade &lt;index&gt;" takes one offer through a real merchant menu as the fake angler (a fake player cannot open a screen), "give" fills the angler's
 * pockets, "skip &lt;days&gt;" moves the clock the board turns by, "catalog" names the goods that are no item,
 * "villager &lt;profession&gt;" lists what a villager of that trade offers, and "spot" says where the terminal is
 * and what stands there.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class CouncilProbe {
    private CouncilProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("council")
                                .then(Commands.literal("status").executes(CouncilProbe::status))
                                .then(Commands.literal("spot").executes(CouncilProbe::spot))
                                .then(Commands.literal("dome")
                                        .then(Commands.literal("first").executes(context -> aim(context, null)))
                                        .then(Commands.argument("cx", IntegerArgumentType.integer(-1000, 1000))
                                                .then(Commands.argument("cz", IntegerArgumentType.integer(-1000, 1000)).executes(context -> aim(context,
                                                        new CouncilSpecialties.Cell(IntegerArgumentType.getInteger(context, "cx"), IntegerArgumentType.getInteger(context, "cz")))))))
                                .then(Commands.literal("catalog").executes(CouncilProbe::catalog))
                                .then(Commands.literal("unlock")
                                        .then(Commands.argument("proof", StringArgumentType.word()).executes(CouncilProbe::unlock)))
                                .then(Commands.literal("keel").executes(CouncilProbe::keel))
                                .then(Commands.literal("sub").executes(CouncilProbe::sub))
                                .then(Commands.literal("orphan").executes(CouncilProbe::orphan))
                                .then(Commands.literal("reclaim")
                                        .then(Commands.argument("ship", StringArgumentType.word()).executes(CouncilProbe::reclaim)))
                                .then(Commands.literal("race")
                                        .then(Commands.literal("open")
                                                .then(Commands.argument("index", IntegerArgumentType.integer(0, 64)).executes(CouncilProbe::raceOpen)))
                                        .then(Commands.literal("take")
                                                .then(Commands.argument("who", IntegerArgumentType.integer(0, 1)).executes(CouncilProbe::raceTake)))
                                        .then(Commands.literal("close").executes(CouncilProbe::raceClose)))
                                .then(Commands.literal("survey").executes(CouncilProbe::survey))
                                .then(Commands.literal("column")
                                        .then(Commands.argument("x", IntegerArgumentType.integer())
                                                .then(Commands.argument("z", IntegerArgumentType.integer()).executes(CouncilProbe::column))))
                                .then(Commands.literal("clear").executes(CouncilProbe::clear))
                                .then(Commands.literal("use")
                                        .then(Commands.argument("item", ResourceLocationArgument.id()).executes(CouncilProbe::use)))
                                .then(Commands.literal("sonar").executes(CouncilProbe::sonar))
                                .then(Commands.literal("bag")
                                        .then(Commands.argument("tier", StringArgumentType.word()).executes(CouncilProbe::bag)))
                                .then(Commands.literal("skip")
                                        .then(Commands.argument("days", IntegerArgumentType.integer(0, 10000)).executes(CouncilProbe::skip)))
                                .then(Commands.literal("trade")
                                        .then(Commands.argument("index", IntegerArgumentType.integer(0, 64)).executes(CouncilProbe::trade)))
                                .then(Commands.literal("give")
                                        .then(Commands.argument("item", ResourceLocationArgument.id())
                                                .then(Commands.argument("count", IntegerArgumentType.integer(1, 4096)).executes(CouncilProbe::give))))
                                .then(Commands.literal("villager")
                                        .then(Commands.argument("profession", StringArgumentType.word()).executes(CouncilProbe::villager))))));
    }

    /** The terminal of another dome's cell, set by "dome", that "status" and "trade" use in place of the first dome's; none for the first. */
    private static BlockPos aimed;

    private static int aim(CommandContext<CommandSourceStack> context, CouncilSpecialties.Cell cell) {
        JsonObject json = new JsonObject();
        Optional<CouncilSite.Spot> real = cell == null ? Optional.empty()
                : FirstAirlock.locateDome(context.getSource().getLevel(), CouncilSpecialties.centreX(cell), CouncilSpecialties.centreZ(cell))
                        .map(dome -> CouncilSite.of(dome.centre(), dome.door())).filter(spot -> CouncilSpecialties.cellOf(spot.pos().asLong()).equals(cell));
        aimed = cell == null ? null : real.map(CouncilSite.Spot::pos).orElseGet(() -> new BlockPos(CouncilSpecialties.centreX(cell) - TERMINAL_OFFSET, TERMINAL_Y, CouncilSpecialties.centreZ(cell)));
        json.addProperty("aimed", aimed != null);
        json.addProperty("airlock", real.isPresent());
        real.ifPresent(spot -> {
            json.add("terminal", cell(spot.pos()));
            json.addProperty("facing", spot.facing().getName());
        });
        return say(context.getSource(), json);
    }

    private static final int TERMINAL_OFFSET = 70;
    private static final int TERMINAL_Y = -40;

    private static Optional<BlockPos> terminal(ServerLevel level) {
        return aimed != null ? Optional.of(aimed) : firstSpot(level).map(CouncilSite.Spot::pos);
    }

    private static Optional<CouncilSite.Spot> firstSpot(ServerLevel level) {
        return FirstAirlock.locateDome(level, 0, 0).map(dome -> CouncilSite.of(dome.centre(), dome.door()));
    }

    private static int say(CommandSourceStack source, JsonObject json) {
        com.mojang.logging.LogUtils.getLogger().info("council probe: {}", json);
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return 1;
    }

    private static int status(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        Optional<BlockPos> terminal = terminal(level);
        if (terminal.isEmpty()) {
            return say(context.getSource(), json);
        }
        BlockPos pos = terminal.get();
        CouncilTrader trader = new CouncilTrader(level, pos, AnglerProbe.angler(level));
        json.addProperty("epoch", CouncilBoard.of(level).today(level));
        json.add("terminal", cell(pos));
        json.addProperty("dome", CouncilSpecialties.nameAt(pos.asLong()));
        json.addProperty("specialty", CouncilSpecialties.at(pos.asLong()).key());
        json.addProperty("title", CouncilTrader.title(pos).getString());
        JsonArray near = new JsonArray();
        CouncilSpecialties.neighbours(pos.asLong()).forEach(n -> near.add(n.name() + "|" + n.specialty().key() + "|" + n.bearing() + "|" + n.distance()));
        json.add("neighbours", near);
        JsonArray offers = new JsonArray();
        for (MerchantOffer offer : trader.offers()) {
            JsonObject entry = new JsonObject();
            entry.addProperty("cost", describe(offer.getBaseCostA()));
            entry.addProperty("shown", describe(CouncilPrice.shown(offer, offer.getCostA())));
            offer.getItemCostB().ifPresent(part -> entry.addProperty("cost_b", part.count() + " " + BuiltInRegistries.ITEM.getKey(part.item().value())));
            entry.addProperty("result", describe(offer.getResult()));
            entry.addProperty("uses", offer.getUses());
            entry.addProperty("max", offer.getMaxUses());
            offers.add(entry);
        }
        json.add("offers", offers);
        return say(context.getSource(), json);
    }

    private static JsonArray cell(BlockPos pos) {
        JsonArray array = new JsonArray();
        array.add(pos.getX());
        array.add(pos.getY());
        array.add(pos.getZ());
        return array;
    }

    private static String describe(ItemStack stack) {
        return stack.getCount() + " " + BuiltInRegistries.ITEM.getKey(stack.getItem());
    }

    private static int spot(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        firstSpot(level).ifPresent(spot -> {
            json.add("terminal", cell(spot.pos()));
            json.addProperty("facing", spot.facing().getName());
            json.addProperty("block", BuiltInRegistries.BLOCK.getKey(level.getBlockState(spot.pos()).getBlock()).toString());
            json.addProperty("below", BuiltInRegistries.BLOCK.getKey(level.getBlockState(spot.barrel()).getBlock()).toString());
        });
        return say(context.getSource(), json);
    }

    private static int catalog(CommandContext<CommandSourceStack> context) {
        List<String> ids = new ArrayList<>();
        CouncilRules.TIERS.forEach(tier -> tier.forEach(request -> ids.add(request.item())));
        CouncilRules.WARES.forEach(ware -> ids.add(ware.item()));
        CouncilRules.BUYBACKS.forEach(buyback -> ids.add(buyback.item()));
        CouncilSpecialties.ALL.forEach(specialty -> {
            specialty.wares().forEach(ware -> ids.add(ware.item()));
            ids.add(specialty.wanted().item());
        });
        CouncilRules.VILLAGER_TRADES.values().forEach(levels -> levels.forEach(trades -> trades.forEach(trade -> {
            ids.add(trade.give());
            ids.add(trade.get());
        })));
        CouncilRules.OTHER_TRADES.forEach(trades -> trades.forEach(trade -> {
            ids.add(trade.give());
            ids.add(trade.get());
        }));
        JsonArray missing = new JsonArray();
        ids.stream().distinct().filter(id -> !BuiltInRegistries.ITEM.containsKey(ResourceLocation.parse(id))).forEach(missing::add);
        JsonObject json = new JsonObject();
        json.addProperty("checked", ids.stream().distinct().count());
        json.add("missing", missing);
        return say(context.getSource(), json);
    }

    private static int clear(CommandContext<CommandSourceStack> context) {
        FakePlayer angler = AnglerProbe.angler(context.getSource().getLevel());
        angler.getInventory().clearContent();
        return say(context.getSource(), inventory(angler));
    }

    /** Uses one of the angler's items from the main hand, as a right-click in the air does, and reports what is left and what it gave. */
    private static int use(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        FakePlayer angler = AnglerProbe.angler(level);
        ResourceLocation id = ResourceLocationArgument.getId(context, "item");
        JsonObject json = new JsonObject();
        for (ItemStack stack : angler.getInventory().items) {
            if (!stack.isEmpty() && BuiltInRegistries.ITEM.getKey(stack.getItem()).equals(id)) {
                angler.setItemInHand(net.minecraft.world.InteractionHand.MAIN_HAND, stack);
                var result = stack.use(level, angler, net.minecraft.world.InteractionHand.MAIN_HAND);
                json.addProperty("used", result.getResult().consumesAction());
                break;
            }
        }
        angler.setItemInHand(net.minecraft.world.InteractionHand.MAIN_HAND, ItemStack.EMPTY);
        json.add("inventory", inventory(angler));
        return say(context.getSource(), json);
    }

    /** Awards the angler an advancement by its short name (dome, steam, lv, mv), which is what a player does to open the wares behind it. */
    private static int unlock(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        String name = StringArgumentType.getString(context, "proof");
        String proof = name.equals("dome") ? CouncilRules.DOME : "packpack:council/" + name;
        CouncilGoods.FAKE_PROOFS.add(proof);
        JsonObject json = new JsonObject();
        json.addProperty("reached", CouncilGoods.proven(AnglerProbe.angler(level), proof));
        return say(context.getSource(), json);
    }

    /** Whether the player's sub counts as lost, where a keel would go, and where the start storage says the sub is. */
    private static int keel(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        Keel.Standing standing = Keel.standing(level);
        json.addProperty("lost", standing == Keel.Standing.LOST);
        json.addProperty("standing", standing.name());
        LaunchedSub.locate(level).ifPresent(sub -> json.addProperty("live", sub.live()));
        firstSpot(level).flatMap(spot -> Keel.site(level, spot.pos())).ifPresent(site -> json.add("site", cell(site)));
        json.add("origin", cell(StartStorage.origin(level)));
        json.addProperty("launched", level.getServer().getCommandStorage().get(StartStorage.ID).contains(LaunchedSub.KEY));
        return say(context.getSource(), json);
    }

    /** The launch record as it stands and whether Sable has the ship loaded, which asks nothing of her and holds nothing. */
    private static int sub(CommandContext<CommandSourceStack> context) {
        JsonObject json = new JsonObject();
        LaunchedSub.locate(context.getSource().getLevel()).ifPresent(sub -> {
            json.addProperty("ship", sub.ship().toString());
            json.addProperty("live", sub.live());
            sub.position().ifPresent(at -> json.add("position", cell(BlockPos.containing(at))));
        });
        return say(context.getSource(), json);
    }

    /** Makes the launch record name a ship that does not exist, as a sub destroyed while nobody was near would leave it. */
    private static int orphan(CommandContext<CommandSourceStack> context) {
        JsonObject json = new JsonObject();
        LaunchedSub.locate(context.getSource().getLevel()).ifPresent(sub -> json.addProperty("was", sub.ship().toString()));
        return rename(context, java.util.UUID.randomUUID().toString(), json);
    }

    private static int reclaim(CommandContext<CommandSourceStack> context) {
        return rename(context, StringArgumentType.getString(context, "ship"), new JsonObject());
    }

    private static int rename(CommandContext<CommandSourceStack> context, String ship, JsonObject json) {
        var server = context.getSource().getServer();
        var storage = server.getCommandStorage().get(StartStorage.ID).copy();
        var note = storage.getCompound(LaunchedSub.KEY);
        note.putString("ship", ship);
        storage.put(LaunchedSub.KEY, note);
        server.getCommandStorage().set(StartStorage.ID, storage);
        return say(context.getSource(), json);
    }

    private static final com.mojang.authlib.GameProfile RIVAL = new com.mojang.authlib.GameProfile(
            java.util.UUID.fromString("0d8f3a52-6b1c-4e7a-8f20-5a9c1e4b7d33"), "[PackPackRival]");
    private static final MerchantMenu[] raceMenus = new MerchantMenu[2];
    private static final FakePlayer[] racers = new FakePlayer[2];

    /**
     * Two players with a screen each open at one terminal, the rival holding what the angler holds, both with the offer's
     * goods in the result slot. The takes are separate commands, as separate players' clicks are separate packets: a
     * function a trade starts only runs when the command that started it is over.
     */
    private static int raceOpen(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        Optional<CouncilSite.Spot> spot = firstSpot(level);
        if (spot.isEmpty()) {
            return say(context.getSource(), json);
        }
        racers[0] = AnglerProbe.angler(level);
        racers[1] = net.neoforged.neoforge.common.util.FakePlayerFactory.get(level, RIVAL);
        racers[1].getInventory().clearContent();
        for (ItemStack stack : racers[0].getInventory().items) {
            racers[1].getInventory().add(stack.copy());
        }
        int index = IntegerArgumentType.getInteger(context, "index");
        JsonArray shown = new JsonArray();
        for (int i = 0; i < 2; i++) {
            CouncilTrader trader = new CouncilTrader(level, spot.get().pos(), racers[i]);
            trader.setTradingPlayer(racers[i]);
            raceMenus[i] = trader.menu(i + 1, racers[i].getInventory());
            if (index < raceMenus[i].getOffers().size()) {
                raceMenus[i].setSelectionHint(index);
                raceMenus[i].tryMoveItems(index);
            }
            shown.add(raceMenus[i].getSlot(2).hasItem());
        }
        json.add("shown", shown);
        return say(context.getSource(), json);
    }

    private static int raceTake(CommandContext<CommandSourceStack> context) {
        int who = IntegerArgumentType.getInteger(context, "who");
        raceMenus[who].clicked(2, 0, net.minecraft.world.inventory.ClickType.QUICK_MOVE, racers[who]);
        return say(context.getSource(), new JsonObject());
    }

    /** Closes both screens and says what each player holds. */
    private static int raceClose(CommandContext<CommandSourceStack> context) {
        JsonObject json = new JsonObject();
        for (int i = 0; i < 2; i++) {
            raceMenus[i].removed(racers[i]);
        }
        json.add("inventory", inventory(racers[0]));
        json.add("rival", inventory(racers[1]));
        racers[1].getInventory().clearContent();
        return say(context.getSource(), json);
    }

    /** The blocks of the column at x and z from the sea floor's neighbourhood up, to see what a spot stands on. */
    private static int column(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        int x = IntegerArgumentType.getInteger(context, "x");
        int z = IntegerArgumentType.getInteger(context, "z");
        JsonObject json = new JsonObject();
        for (var type : net.minecraft.world.level.levelgen.Heightmap.Types.values()) {
            if (type.sendToClient() || type.name().contains("WG") || type.name().contains("FLOOR")) {
                json.addProperty("height " + type.name(), level.getHeight(type, x, z));
            }
        }
        int[] bands = {-30, 180};
        for (int from : bands) {
            for (int y = from; y <= from + 12; y++) {
                BlockPos pos = new BlockPos(x, y, z);
                json.addProperty(Integer.toString(y), BuiltInRegistries.BLOCK.getKey(level.getBlockState(pos).getBlock()).toString()
                        + (level.getBlockState(pos).isFaceSturdy(level, pos, net.minecraft.core.Direction.UP) ? " sturdy" : ""));
            }
        }
        return say(context.getSource(), json);
    }

    /** Every place the keel kit would be tried and why each was turned down. */
    private static int survey(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        JsonArray lines = new JsonArray();
        firstSpot(level).ifPresent(spot -> Keel.survey(level, spot.pos()).forEach(lines::add));
        json.add("sites", lines);
        return say(context.getSource(), json);
    }

    /** Whether the angler has a sonar fitted, and what the readout line for the nearest dome says from the terminal's place. */
    private static int sonar(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        json.addProperty("fitted", CouncilGoods.hasSonar(AnglerProbe.angler(level)));
        return say(context.getSource(), json);
    }

    /** Opens a bag as the angler would: what its table gives, as item counts. */
    private static int bag(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        JsonObject json = new JsonObject();
        for (ItemStack given : CouncilGoods.roll(level, AnglerProbe.angler(level), StringArgumentType.getString(context, "tier"))) {
            json.addProperty(BuiltInRegistries.ITEM.getKey(given.getItem()).toString(), json.has(BuiltInRegistries.ITEM.getKey(given.getItem()).toString())
                    ? json.get(BuiltInRegistries.ITEM.getKey(given.getItem()).toString()).getAsInt() + given.getCount() : given.getCount());
        }
        return say(context.getSource(), json);
    }

    private static int skip(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        CouncilBoard.of(level).skipDays(IntegerArgumentType.getInteger(context, "days"));
        return say(context.getSource(), new JsonObject());
    }

    private static int give(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        FakePlayer angler = AnglerProbe.angler(level);
        ResourceLocation id = ResourceLocationArgument.getId(context, "item");
        int left = IntegerArgumentType.getInteger(context, "count");
        while (left > 0) {
            ItemStack stack = new ItemStack(BuiltInRegistries.ITEM.get(id), 1);
            stack.setCount(Math.min(left, stack.getMaxStackSize()));
            left -= stack.getCount();
            angler.getInventory().add(stack);
        }
        return say(context.getSource(), inventory(angler));
    }

    private static JsonObject inventory(FakePlayer angler) {
        TreeMap<String, Integer> counts = new TreeMap<>();
        for (ItemStack stack : angler.getInventory().items) {
            if (!stack.isEmpty()) {
                counts.merge(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(), stack.getCount(), Integer::sum);
            }
        }
        JsonObject json = new JsonObject();
        counts.forEach(json::addProperty);
        return json;
    }

    /** One offer through the menu's own paths: the selection fills the pay slots, and the result is taken as a shift click does. */
    private static int trade(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        FakePlayer angler = AnglerProbe.angler(level);
        JsonObject json = new JsonObject();
        Optional<BlockPos> terminal = terminal(level);
        int index = IntegerArgumentType.getInteger(context, "index");
        if (terminal.isEmpty()) {
            return say(context.getSource(), json);
        }
        try {
            return trade(context.getSource(), level, angler, terminal.get(), index, json);
        } catch (RuntimeException e) {
            com.mojang.logging.LogUtils.getLogger().error("council trade probe", e);
            throw e;
        }
    }

    private static int trade(CommandSourceStack source, ServerLevel level, FakePlayer angler, BlockPos pos, int index, JsonObject json) {
        CouncilTrader trader = new CouncilTrader(level, pos, angler);
        trader.setTradingPlayer(angler);
        MerchantMenu menu = new MerchantMenu(1, angler.getInventory(), trader);
        boolean ready = false;
        if (index < menu.getOffers().size()) {
            menu.setSelectionHint(index);
            menu.tryMoveItems(index);
            ready = menu.getSlot(2).hasItem();
            if (ready) {
                menu.quickMoveStack(angler, 2);
            }
        }
        json.addProperty("ready", ready);
        menu.removed(angler);
        json.add("inventory", inventory(angler));
        JsonArray tanks = new JsonArray();
        for (ItemStack stack : angler.getInventory().items) {
            if (stack.is(BuiltInRegistries.ITEM.get(ResourceLocation.parse("create:copper_backtank")))) {
                JsonObject tank = new JsonObject();
                tank.addProperty("air", com.simibubi.create.content.equipment.armor.BacktankUtil.getAir(stack));
                tank.addProperty("max", com.simibubi.create.content.equipment.armor.BacktankUtil.maxAir(stack));
                tanks.add(tank);
            }
        }
        json.add("tanks", tanks);
        return say(source, json);
    }

    private static int villager(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        VillagerProfession profession = BuiltInRegistries.VILLAGER_PROFESSION.get(ResourceLocation.withDefaultNamespace(StringArgumentType.getString(context, "profession")));
        Villager villager = EntityType.VILLAGER.create(level);
        villager.setVillagerData(villager.getVillagerData().setProfession(profession).setLevel(1));
        JsonArray offers = new JsonArray();
        for (MerchantOffer offer : villager.getOffers()) {
            offers.add(describe(offer.getBaseCostA()) + " -> " + describe(offer.getResult()));
        }
        JsonObject json = new JsonObject();
        json.add("offers", offers);
        return say(context.getSource(), json);
    }
}
